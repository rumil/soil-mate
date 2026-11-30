"""Cycles, wet anchor, watering threshold (6.2) and the drying forecast (6.4)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest

from custom_components.soil_mate.core.cycles import (
    CEILING,
    Cycle,
    build_cycles,
    since_reset,
    watering_threshold,
    wet_anchor,
)
from custom_components.soil_mate.core.detection import detect
from custom_components.soil_mate.core.forecast import (
    Confidence,
    baseline,
    first_below,
    forecast,
    slope_per_hour,
    smooth,
)
from custom_components.soil_mate.core.profile import WateringStyle
from custom_components.soil_mate.core.status import SAFETY_FLOOR
from tools.synthetic import Scenario, simulate

T0 = datetime(2026, 9, 1, tzinfo=UTC)


def line(start: datetime, level: float, rate: float, n: int) -> list[tuple[datetime, float]]:
    return [(start + timedelta(hours=k), level - rate * k) for k in range(n)]


def cycle(start: datetime, points: list[tuple[datetime, float]], end: bool = True) -> Cycle:
    return Cycle(start, points[-1][0] if end else None, 15.0, points[0][1], tuple(points))


def test_threshold_is_bounded_per_style() -> None:
    assert watering_threshold(40, WateringStyle.TOP_DRY) == 20
    assert watering_threshold(40, WateringStyle.KEEP_MOIST) == 26
    # Low-reading pot: never below the safety floor. Very wet pot: never above the ceiling.
    assert (
        watering_threshold(20, WateringStyle.KEEP_MOIST) == SAFETY_FLOOR[WateringStyle.KEEP_MOIST]
    )
    assert watering_threshold(90, WateringStyle.TOP_DRY) == CEILING[WateringStyle.TOP_DRY]
    assert watering_threshold(90, WateringStyle.TOP_DRY, floor=40) == 40


def test_anchor_needs_two_plateaus_and_uses_a_high_percentile() -> None:
    def with_plateau(value: float | None) -> Cycle:
        return Cycle(T0, T0 + timedelta(days=5), 15, value, ())

    assert wet_anchor([with_plateau(40)]) is None
    assert wet_anchor([with_plateau(None), with_plateau(40)]) is None
    # A light watering (25) does not drag the anchor down.
    assert wet_anchor([with_plateau(p) for p in (40, 42, 25, 41)]) == pytest.approx(41.25)


def test_cycles_from_detection_with_plateau_reset_and_shift() -> None:
    curve = simulate(Scenario(seed=4, moved_at=25.5))
    hours = curve.hours
    result = detect(hours)
    cycles = build_cycles(hours, result)
    assert len(cycles) == len(result.waterings)
    assert cycles[-1].end is None and not cycles[-1].complete
    assert all(c.plateau is not None for c in cycles[:-1])
    truth = {w.at.replace(minute=0): w.plateau for w in curve.truth}
    for c in cycles[:3]:
        assert c.plateau == pytest.approx(truth[c.start], abs=4)
    # The shift ends the running cycle and later anchors ignore cycles before it.
    shift = result.shifts[0].at
    assert any(c.end == shift for c in cycles)
    assert all(c.start >= shift for c in since_reset(cycles, [shift]))
    # Given waterings (e.g. the confirmed reference set) replace detected ones.
    given = build_cycles(hours, result, waterings=[hours[30].start])
    assert len(given) == 1 and given[0].before == result.levels[29]


def test_helpers() -> None:
    noisy = [(T0 + timedelta(hours=k), v) for k, v in enumerate([30, 30, 5, 30, 29, 29, 28])]
    assert min(v for _, v in smooth(noisy)) >= 28
    assert first_below(noisy, 29) == T0 + timedelta(hours=3)
    assert slope_per_hour(line(T0, 30, 0.1, 24)) == pytest.approx(-0.1)
    assert slope_per_hour(line(T0, 30, 0.1, 3)) is None


def test_forecast_on_regular_pot_is_close() -> None:
    history = [
        cycle(T0 + timedelta(days=7 * k), line(T0 + timedelta(days=7 * k), 40, 0.12, 200))
        for k in range(3)
    ]
    start = T0 + timedelta(days=21)
    running = cycle(start, line(start, 40, 0.12, 80), end=False)
    now = start + timedelta(hours=79)
    level = running.points[-1][1]
    truth = start + timedelta(hours=(40 - 20) / 0.12)
    for model in (forecast, baseline):
        result = model(now, level, running, history, 20)
        assert result is not None
        assert abs((result.due - truth).total_seconds()) < 6 * 3600
        assert result.earliest <= truth <= result.latest
    ours = forecast(now, level, running, history, 20)
    assert (
        ours is not None
        and ours.confidence is Confidence.HIGH
        and ours.rate_per_day == pytest.approx(2.88)
    )


def test_forecast_scales_to_faster_drying_now() -> None:
    history = [
        cycle(T0 + timedelta(days=7 * k), line(T0 + timedelta(days=7 * k), 40, 0.1, 210))
        for k in range(3)
    ]
    start = T0 + timedelta(days=21)
    running = cycle(start, line(start, 40, 0.2, 80), end=False)  # heating season: twice as fast
    now = start + timedelta(hours=79)
    result = forecast(now, running.points[-1][1], running, history, 20)
    assert result is not None
    truth = start + timedelta(hours=100)
    assert abs((result.due - truth).total_seconds()) < 8 * 3600


def test_forecast_edge_cases() -> None:
    start = T0
    running = cycle(start, line(start, 30, 0.1, 30), end=False)
    now = start + timedelta(hours=29)
    # No history: the running cycle's own fit, low confidence.
    alone = forecast(now, 27.1, running, [], 20)
    assert alone is not None and alone.confidence is Confidence.LOW
    assert baseline(now, 27.1, running, [], 20) is None
    # Already below the threshold.
    reached = forecast(now, 19, running, [], 20)
    assert reached is not None and reached.due == now and reached.confidence is Confidence.HIGH
    assert baseline(now, 19, running, [], 20) is not None
    # Not drying (flat) and nothing to learn from: no forecast rather than a made-up date.
    flat = cycle(start, line(start, 30, 0.0, 30), end=False)
    assert forecast(now, 30, flat, [], 20) is None
    assert baseline(now, 30, flat, [], 20) is None
    # A past cycle watered before the threshold still informs the forecast (extended).
    short = cycle(T0 - timedelta(days=7), line(T0 - timedelta(days=7), 40, 0.1, 120))
    extended = forecast(now, 27.1, running, [short], 20)
    assert extended is not None and extended.method == "profile+fit"
