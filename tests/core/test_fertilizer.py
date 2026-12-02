"""Fertilizer level, EC evidence and liquid fertilizer joining the watering (D-093)."""

from __future__ import annotations

import json
from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest

from custom_components.soil_mate.core.detection import HourStat
from custom_components.soil_mate.core.fertilizer import (
    WITH_FERTILIZER,
    EcEvidence,
    EcUse,
    FertilizerLevel,
    FertilizerState,
    days_until_empty,
    ec_evidence,
    fertilizer_state,
    record_fraction,
    sync_with_watering,
    with_kind,
)
from custom_components.soil_mate.core.routines import FertilizingMode
from custom_components.soil_mate.core.tasks import Severity, TaskCandidate, TaskType

FIXTURES = Path(__file__).parents[1] / "fixtures"
SEASON = frozenset(range(3, 10))
REST = frozenset({11, 12, 1, 2})
TODAY = date(2026, 6, 10)


def _at(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, 10, tzinfo=UTC)


def _state(
    last: date | None,
    *,
    today: date = TODAY,
    evidence: EcEvidence | None = None,
    mode: FertilizingMode = FertilizingMode.LIQUID,
) -> FertilizerState:
    state = fertilizer_state(
        mode=mode,
        last_fertilized=_at(last) if last else None,
        today=today,
        period_days=30,
        allowed_months=SEASON,
        rest_months=REST,
        evidence=evidence,
    )
    assert state is not None
    return state


# ----- level from the record --------------------------------------------------------------------


def test_level_follows_the_record() -> None:
    assert _state(TODAY).level is FertilizerLevel.OK
    fresh = _state(TODAY)
    assert fresh.fraction == 1.0 and fresh.days_left == 30 and not fresh.resting
    low = _state(TODAY - timedelta(days=22))
    assert low.level is FertilizerLevel.LOW and low.days_left == 8
    empty = _state(TODAY - timedelta(days=30))
    assert empty.level is FertilizerLevel.EMPTY and empty.days_left == 0
    assert _state(TODAY - timedelta(days=90)).fraction == 0.0


def test_unknown_without_a_record_and_none_when_off() -> None:
    state = _state(None)
    assert state.level is FertilizerLevel.UNKNOWN and state.fraction is None
    assert state.ec is EcUse.NO_SENSOR
    assert _state(None, evidence=EcEvidence(EcUse.WAITING)).ec is EcUse.WAITING
    off = fertilizer_state(
        mode=FertilizingMode.OFF,
        last_fertilized=None,
        today=TODAY,
        period_days=30,
        allowed_months=SEASON,
        rest_months=REST,
        evidence=None,
    )
    assert off is None


def test_rest_period_slows_use_and_marks_resting() -> None:
    # 30 days in December use half the fertilizer.
    assert record_fraction(date(2026, 12, 1), date(2026, 12, 31), 30, REST) == pytest.approx(0.5)
    winter = _state(date(2026, 11, 1), today=date(2026, 12, 15))
    assert winter.resting
    assert days_until_empty(0.5, date(2026, 12, 1), 30, REST) == 30


def test_ec_counts_only_for_the_same_fertilizing() -> None:
    last = TODAY - timedelta(days=15)  # half used by the record
    used = EcEvidence(EcUse.USED, _at(last), response=0.2, current=0.2)  # all still there
    state = _state(last, evidence=used)
    assert state.ec is EcUse.USED and state.fraction == 0.75 and state.ec_change == 22
    gone = EcEvidence(EcUse.USED, _at(last), response=0.2, current=-0.05)
    assert _state(last, evidence=gone).fraction == 0.25
    older = EcEvidence(EcUse.USED, _at(last - timedelta(days=30)), response=0.2, current=0.2)
    stale = _state(last, evidence=older)
    assert stale.ec is EcUse.WAITING and stale.fraction == 0.5
    silent = EcEvidence(EcUse.NO_RESPONSE, _at(last), response=0.01)
    assert _state(last, evidence=silent).fraction == 0.5


# ----- liquid fertilizer with the watering ------------------------------------------------------


def _task(task_type: TaskType, *reasons: str) -> TaskCandidate:
    return TaskCandidate(
        key=f"plant:p:{task_type.value}:x",
        plant_id="p",
        task_type=task_type,
        due=TODAY,
        severity=Severity.WARNING,
        reasons=reasons,
    )


WATER = _task(TaskType.WATER, "below_threshold", "learned")
FERTILIZE = _task(TaskType.FERTILIZE, "fertilize", "liquid")
LIQUID = FertilizingMode.LIQUID


def test_fertilizer_due_this_week_joins_the_watering() -> None:
    soon = TODAY + timedelta(days=5)
    tasks = sync_with_watering([WATER], mode=LIQUID, due=soon, today=TODAY)
    assert [t.reasons for t in tasks] == [("below_threshold", "learned", WITH_FERTILIZER)]
    overdue = sync_with_watering([WATER, FERTILIZE], mode=LIQUID, due=TODAY, today=TODAY)
    assert [t.task_type for t in overdue] == [TaskType.WATER]
    assert WITH_FERTILIZER in overdue[0].reasons


def test_fertilizer_waits_or_stays_its_own_task() -> None:
    later = TODAY + timedelta(days=8)
    assert sync_with_watering([WATER], mode=LIQUID, due=later, today=TODAY) == (WATER,)
    # Without a watering an overdue fertilizing is never held back.
    assert sync_with_watering([FERTILIZE], mode=LIQUID, due=TODAY, today=TODAY) == (FERTILIZE,)
    # Dried-out soil: plain water first, fertilizer on moist soil later.
    dry = _task(TaskType.WATER, "below_safety_floor")
    assert sync_with_watering([dry, FERTILIZE], mode=LIQUID, due=TODAY, today=TODAY) == (dry,)
    # Sticks are not given with water.
    sticks = sync_with_watering(
        [WATER, FERTILIZE], mode=FertilizingMode.LONG_ACTING, due=TODAY, today=TODAY
    )
    assert sticks == (WATER, FERTILIZE)
    assert sync_with_watering([WATER], mode=LIQUID, due=None, today=TODAY) == (WATER,)


def test_fertilizing_tasks_carry_the_kind() -> None:
    plain = _task(TaskType.FERTILIZE, "fertilize")
    tagged = with_kind([plain, WATER], FertilizingMode.LONG_ACTING)
    assert tagged[0].reasons == ("fertilize", "long_acting") and tagged[1] is WATER


# ----- EC on the committed real data ------------------------------------------------------------


def _hours(rows: list[list[float]]) -> list[HourStat]:
    return [HourStat(datetime.fromtimestamp(r[0], UTC), r[1], r[2], r[3]) for r in rows]


def _real(label: str) -> tuple[list[HourStat], list[HourStat], list[datetime]]:
    data = json.loads((FIXTURES / "real" / f"{label}.json").read_text(encoding="utf-8"))
    reference = json.loads((FIXTURES / "reference" / "fertilizings.json").read_text())
    times = [datetime.fromtimestamp(f["at"], UTC) for f in reference["plants"][label]]
    return _hours(data["hourly"]["moisture"]), _hours(data["hourly"]["conductivity"]), times


def test_sticks_show_in_the_pots_ec() -> None:
    moisture, ec, (sticks,) = _real("plant_d")
    early = ec_evidence(moisture, ec, sticks, sticks + timedelta(days=3))
    assert early.use is EcUse.WAITING  # slow release: no verdict before the week is over
    later = ec_evidence(moisture, ec, sticks, sticks + timedelta(days=20))
    assert later.use is EcUse.USED and later.response is not None and later.response > 0.12
    assert later.current is not None and later.current > 0.12


def test_ec_near_the_sensor_floor_is_not_used() -> None:
    moisture, ec, times = _real("plant_b")
    for at in times:
        assert ec_evidence(moisture, ec, at, at + timedelta(days=10)).use is EcUse.LOW_EC


def test_liquid_fertilizing_often_leaves_no_trace() -> None:
    """In the owner's pots most liquid fertilizings did not move EC above the pot's own drift."""
    verdicts = []
    for label in ("plant_a", "plant_c", "plant_e"):
        moisture, ec, times = _real(label)
        verdicts += [ec_evidence(moisture, ec, at, at + timedelta(days=10)).use for at in times]
    assert verdicts.count(EcUse.NO_RESPONSE) >= 4
    assert set(verdicts) <= {EcUse.NO_RESPONSE, EcUse.USED}


def test_no_sensor_and_no_fertilizing() -> None:
    now = datetime(2026, 6, 10, tzinfo=UTC)
    assert ec_evidence([], [], now, now).use is EcUse.NO_SENSOR
    moisture, ec, _ = _real("plant_d")
    assert ec_evidence(moisture, ec, None, now).use is EcUse.WAITING
