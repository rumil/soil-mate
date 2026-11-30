"""Air humidity and temperature warnings (brief 6.6)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from custom_components.soil_mate.core.air import AirProblem, evaluate_air
from custom_components.soil_mate.core.detection import HourStat

NOW = datetime(2026, 11, 30, 12, tzinfo=UTC)
LIMITS = {"humidity_min": 40, "temperature_min": 15, "temperature_max": 28}


def series(values: list[float]) -> list[HourStat]:
    """Hourly stats ending just before NOW."""
    n = len(values)
    return [
        HourStat(NOW - timedelta(hours=n - k), v, v - 0.5, v + 0.5) for k, v in enumerate(values)
    ]


def test_dry_air_on_the_weekly_mean_not_on_a_single_reading() -> None:
    dry = evaluate_air(NOW, series([37.0] * 24 * 7), [], **LIMITS)
    assert dry.problems == (AirProblem.TOO_DRY,) and dry.humidity_7d == 37.0
    # One very dry day in an otherwise humid week is not a problem.
    week = [45.0] * 24 * 6 + [30.0] * 24
    mixed = evaluate_air(NOW, series(week), [], **LIMITS)
    assert mixed.problems == () and mixed.humidity_24h == 30.0
    # Within the sensor margin of the minimum: no warning.
    assert evaluate_air(NOW, series([38.5] * 24 * 7), [], **LIMITS).problems == ()
    # Too little data to judge a week.
    assert evaluate_air(NOW, series([30.0] * 48), [], **LIMITS).problems == ()


def test_temperature_needs_a_few_hours_outside_the_range() -> None:
    draught = [21.0] * 20 + [13.0, 12.5, 14.0, 20.0]
    cold = evaluate_air(NOW, [], series(draught), **LIMITS)
    assert cold.problems == (AirProblem.TOO_COLD,) and cold.temperature_low_24h == 12.0
    single = [21.0] * 23 + [13.0]
    assert evaluate_air(NOW, [], series(single), **LIMITS).problems == ()
    hot = evaluate_air(NOW, [], series([21.0] * 21 + [30.0] * 3), **LIMITS)
    assert hot.problems == (AirProblem.TOO_HOT,) and hot.temperature_high_24h == 30.5
    # Older than 24 h does not count.
    old = series([10.0] * 5 + [21.0] * 24)
    assert evaluate_air(NOW, [], old, **LIMITS).problems == ()


def test_no_data_no_problems() -> None:
    result = evaluate_air(NOW, [], [], **LIMITS)
    assert result.problems == () and result.humidity_7d is None
