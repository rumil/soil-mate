"""Watering detection on hourly statistics (brief 6.3)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from custom_components.soil_mate.core.detection import (
    Detection,
    HourStat,
    detect,
    robust_levels,
)
from tools.synthetic import Scenario, simulate

T0 = datetime(2026, 9, 1, tzinfo=UTC)
TOLERANCE = timedelta(hours=6)


def hours(*rows: tuple[float, float, float], start: int = 0) -> list[HourStat]:
    return [
        HourStat(T0 + timedelta(hours=start + k), mean, low, high)
        for k, (mean, low, high) in enumerate(rows)
    ]


def flat(level: float, n: int) -> list[tuple[float, float, float]]:
    return [(level, level - 1, level + 1)] * n


def _near(truth: datetime, found: Detection) -> bool:
    """Within 6 h; a rise across a gap may have happened anywhere in the gap before it."""
    if found.across_gap:
        return found.at - timedelta(hours=48) <= truth <= found.at
    return abs(truth - found.at) <= TOLERANCE


def _match(truth: list[datetime], found: list[Detection]) -> tuple[int, int]:
    hits = sum(any(_near(t, d) for d in found) for t in truth)
    false = sum(not any(_near(t, d) for t in truth) for d in found)
    return hits, false


def test_spike_with_plateau_is_one_watering() -> None:
    series = hours(*flat(20, 5), (60, 22, 95), (45, 40, 50), (38, 37, 40), *flat(36, 10))
    (watering,) = detect(series).waterings
    assert watering.at == T0 + timedelta(hours=5)
    assert watering.before == 20 and watering.peak == 95 and watering.after == 38
    assert watering.rise == 18 and not watering.slow


def test_unconfirmed_spike_and_dropouts_are_not_waterings() -> None:
    spike = hours(*flat(20, 5), (24, 19, 70), *flat(20, 5))
    assert detect(spike).waterings == ()
    # Dropout hours: normal readings plus single 0-10 % values drag the mean and the minimum down.
    dropouts = hours(*flat(30, 4), (22, 5, 31), (30, 29, 31), (18, 4, 30), *flat(30, 5))
    assert detect(dropouts).waterings == ()
    assert robust_levels(dropouts)[4] == 30.5


def test_rises_within_12_hours_merge() -> None:
    series = hours(*flat(20, 4), (50, 21, 80), *flat(35, 5), (45, 34, 70), *flat(44, 20))
    (watering,) = detect(series).waterings
    assert watering.at == T0 + timedelta(hours=4) and watering.after == 44


def test_gap_rules() -> None:
    before = hours(*flat(20, 5))
    short_gap = hours(*flat(40, 5), start=5 + 20)
    long_gap = hours(*flat(40, 5), start=5 + 72)
    (watering,) = detect(before + short_gap).waterings
    assert watering.across_gap and watering.at == T0 + timedelta(hours=25)
    assert detect(before + long_gap).waterings == ()
    assert detect(hours(*flat(40, 2)) + hours(*flat(20, 3), start=2)).waterings == ()


def test_level_shift_is_not_drying_and_not_after_watering() -> None:
    moved = hours(*flat(36, 6), *flat(17, 6))
    (shift,) = detect(moved).shifts
    assert shift.at == T0 + timedelta(hours=6) and shift.before == 36 and shift.after == 17
    drainage = hours(*flat(20, 4), (70, 21, 95), (60, 55, 66), (45, 44, 48), *flat(33, 6))
    result = detect(drainage)
    assert len(result.waterings) == 1 and result.shifts == ()


@pytest.mark.parametrize(
    "scenario",
    [
        Scenario(seed=1),
        Scenario(seed=2, dropouts_per_day=15, interval_days=4),
        Scenario(seed=3, topups=[10.3, 30.5], bottom=[20.2, 45.6]),
        Scenario(seed=4, gaps=[(12, 10), (33, 30)], moved_at=25.5),
        Scenario(seed=5, trigger_level=20, plateau=55),
        Scenario(seed=7, plateau=30, interval_days=5, temperature_amplitude=5),
    ],
    ids=["baseline", "many_dropouts", "topups_bottom", "gaps_moved", "high_pot", "low_pot_warm"],
)
def test_synthetic_scenarios_meet_acceptance(scenario: Scenario) -> None:
    """Brief section 13: >= 95 % detected, <= 1 false detection per plant per month."""
    curve = simulate(scenario)
    result = detect(curve.hours)
    hits, false = _match([w.at for w in curve.truth], list(result.waterings))
    assert hits == len(curve.truth)
    assert false <= scenario.days / 30
    if scenario.moved_at is not None:
        moved = T0 + timedelta(days=scenario.moved_at)
        assert any(abs(s.at - moved) <= timedelta(hours=1) for s in result.shifts)
    else:
        assert result.shifts == ()
