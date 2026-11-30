"""Anomalies and sensor failure (brief 6.8)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from custom_components.soil_mate.core.anomalies import (
    AnomalyInputs,
    AnomalySeverity,
    AnomalyType,
    LoggedForecast,
    WateringRise,
    crossing,
    detect_anomalies,
    estimated_level,
)
from custom_components.soil_mate.core.profile import Sensitivity

NOW = datetime(2026, 11, 30, 12, tzinfo=UTC)
STALE = timedelta(hours=12)


def kinds(**kw: object) -> dict[AnomalyType, AnomalySeverity]:
    base: dict[str, object] = {"now": NOW, "stale_after": STALE}
    found = detect_anomalies(AnomalyInputs(**(base | kw)))  # type: ignore[arg-type]
    return {a.kind: a.severity for a in found}


def test_silent_sensor_warning_then_critical() -> None:
    assert kinds(silent=True, last_report=NOW - timedelta(hours=13)) == {
        AnomalyType.SENSOR_SILENT: AnomalySeverity.WARNING
    }
    assert kinds(silent=True, last_report=NOW - timedelta(hours=40)) == {
        AnomalyType.SENSOR_SILENT: AnomalySeverity.CRITICAL
    }
    (never,) = detect_anomalies(AnomalyInputs(NOW, STALE, silent=True))
    assert never.key == "sensor_silent:never"


def test_moved_sensor_is_reported_for_two_days() -> None:
    assert AnomalyType.SENSOR_MOVED in kinds(shifts=(NOW - timedelta(hours=5),))
    assert kinds(shifts=(NOW - timedelta(days=3),)) == {}


def test_wet_too_long_depends_on_sensitivity() -> None:
    wet = {"cycle_start": NOW - timedelta(days=8), "cycle_plateau": 40.0, "level": 39.0}
    assert kinds(sensitivity=Sensitivity.HIGH, **wet) == {
        AnomalyType.WET_TOO_LONG: AnomalySeverity.WARNING
    }
    assert kinds(sensitivity=Sensitivity.LOW, **wet) == {}
    drying = wet | {"level": 35.0}
    assert kinds(sensitivity=Sensitivity.HIGH, **drying) == {}
    very = wet | {"cycle_start": NOW - timedelta(days=15)}
    assert kinds(sensitivity=Sensitivity.HIGH, **very)[AnomalyType.WET_TOO_LONG] is (
        AnomalySeverity.CRITICAL
    )


def test_weak_watering_against_the_usual_rise() -> None:
    start = NOW - timedelta(hours=3)
    usual = tuple(WateringRise(NOW - timedelta(days=7 * k), 20.0) for k in range(5, 0, -1))
    weak = (*usual, WateringRise(start, 6.0))
    (found,) = detect_anomalies(AnomalyInputs(NOW, STALE, cycle_start=start, rises=weak))
    assert found.kind is AnomalyType.WEAK_WATERING and dict(found.details) == {
        "rise": 6,
        "usual": 20,
    }
    assert kinds(cycle_start=start, rises=(*usual, WateringRise(start, 15.0))) == {}
    assert kinds(cycle_start=start, rises=weak[-3:]) == {}  # too little history
    # The running cycle began with a manual watering, not this detection.
    assert kinds(cycle_start=NOW - timedelta(days=2), rises=weak) == {}


def test_forecast_off_uses_the_forecast_made_48_hours_ahead() -> None:
    crossed = NOW
    good = LoggedForecast(NOW - timedelta(hours=60), NOW + timedelta(hours=10))
    bad = LoggedForecast(NOW - timedelta(hours=50), NOW + timedelta(hours=60))
    late = LoggedForecast(NOW - timedelta(hours=10), NOW + timedelta(hours=99))
    assert kinds(crossed_at=crossed, forecasts=(good, late)) == {}
    assert AnomalyType.FORECAST_OFF in kinds(crossed_at=crossed, forecasts=(good, bad, late))
    assert kinds(crossed_at=crossed, forecasts=(late,)) == {}


def test_battery_and_filters() -> None:
    assert kinds(battery=8.0) == {AnomalyType.LOW_BATTERY: AnomalySeverity.WARNING}
    assert kinds(battery=3.0) == {AnomalyType.LOW_BATTERY: AnomalySeverity.CRITICAL}
    assert kinds(battery=50.0) == {}
    found = detect_anomalies(
        AnomalyInputs(NOW, STALE, battery=3.0), enabled=frozenset({AnomalyType.SENSOR_MOVED})
    )
    assert found == []


def test_helpers() -> None:
    assert estimated_level(30.0, NOW - timedelta(days=2), NOW, 3.0) == 24.0
    assert estimated_level(3.0, NOW - timedelta(days=2), NOW, 3.0) == 0.0
    assert estimated_level(30.0, NOW, NOW, None) is None
    points = [(NOW - timedelta(hours=2), 25.0), (NOW - timedelta(hours=1), 19.0)]
    assert crossing(points, 20.0) == NOW - timedelta(hours=1)
    assert crossing(points, 10.0) is None
