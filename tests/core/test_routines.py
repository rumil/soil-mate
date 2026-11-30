"""Routine tasks: repotting, rotating, cleaning, custom and scheduled fertilizing."""

from __future__ import annotations

from datetime import UTC, date, datetime

from custom_components.soil_mate.core.routines import (
    FertilizingMode,
    Routine,
    candidates,
    last_done_dates,
    next_due,
    plant_routines,
    schedule,
)
from custom_components.soil_mate.core.tasks import TaskType

ADDED = date(2026, 11, 30)
SEASON = range(3, 10)  # March - September
REST = (11, 12, 1, 2)


def routines(**kw: object) -> list[Routine]:
    base: dict[str, object] = {
        "fertilizing_mode": FertilizingMode.LIQUID,
        "fertilizing_days": 14,
        "fertilizing_months": SEASON,
        "rest_months": REST,
        "no_fertilizing_in_rest": True,
        "repot_months": 24,
        "rotate_days": 14,
        "clean_days": 30,
    }
    return plant_routines(**(base | kw))  # type: ignore[arg-type]


def test_next_date_counts_from_last_done_and_respects_season_and_rest() -> None:
    fert, repot, rotate, clean = routines()
    assert [r.routine_id for r in (fert, repot, rotate, clean)] == [
        "fertilize",
        "repot",
        "rotate",
        "clean",
    ]
    # Last fed in September: the next feed waits for the season (March), not 14 days.
    assert next_due(fert, date(2026, 9, 20), ADDED) == date(2027, 3, 1)
    assert next_due(fert, date(2027, 5, 1), ADDED) == date(2027, 5, 15)
    # Never repotted: first due one interval after the plant was added, outside the rest period.
    assert next_due(repot, None, ADDED) == date(2029, 3, 1)  # 2028-11-19 falls in the rest
    assert next_due(rotate, date(2026, 11, 20), ADDED) == date(2026, 12, 4)  # no pause by default
    paused = routines(pause_in_rest=True)[2]
    assert next_due(paused, date(2026, 11, 20), ADDED) == date(2027, 3, 1)


def test_fertilizing_modes_and_off_switches() -> None:
    long_acting = routines(fertilizing_mode=FertilizingMode.LONG_ACTING, fertilizing_days=None)
    assert long_acting[0].interval_days == 90
    off = routines(fertilizing_mode=FertilizingMode.OFF, repot_months=0, rotate_days=None)
    assert [r.routine_id for r in off] == ["clean"]
    # A species that never rests and feeds all year.
    year_round = routines(fertilizing_months=range(1, 13), rest_months=())
    assert next_due(year_round[0], date(2026, 12, 1), ADDED) == date(2026, 12, 15)
    # Season entirely inside the rest period: the routine is dropped instead of looping.
    impossible = routines(fertilizing_months=(12,), rest_months=(12,))
    assert all(s.routine.routine_id != "fertilize" for s in schedule(impossible, {}, ADDED))


def test_candidates_are_due_today_or_overdue_with_stable_keys() -> None:
    custom = routines(custom_name="Check for pests", custom_days=7)
    planned = schedule(custom, {"rotate": date(2026, 11, 10), "custom": date(2026, 11, 29)}, ADDED)
    due = candidates("p1", planned, date(2026, 11, 30))
    assert [c.task_type for c in due] == [TaskType.ROTATE]
    assert due[0].key == "plant:p1:rotate:rotate-2026-11-24"
    assert due[0].due == date(2026, 11, 24)
    later = candidates("p1", planned, date(2026, 12, 6))
    assert {c.task_type for c in later} == {TaskType.ROTATE, TaskType.CUSTOM}


def test_last_done_from_events() -> None:
    rs = routines()
    events = [
        ("rotate", datetime(2026, 11, 1, tzinfo=UTC)),
        ("rotate", datetime(2026, 11, 20, tzinfo=UTC)),
        ("fertilize", datetime(2026, 9, 2, tzinfo=UTC)),
        ("unknown", datetime(2026, 11, 29, tzinfo=UTC)),
    ]
    assert last_done_dates(events, rs) == {
        "rotate": date(2026, 11, 20),
        "fertilize": date(2026, 9, 2),
    }
