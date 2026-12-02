"""Anomalies of the plant's care (brief 6.8, D-073)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from custom_components.soil_mate.core.anomalies import (
    AnomalyInputs,
    AnomalySeverity,
    AnomalyType,
    WateringRise,
    detect_anomalies,
)
from custom_components.soil_mate.core.profile import Sensitivity

NOW = datetime(2026, 11, 30, 12, tzinfo=UTC)


def kinds(**kw: object) -> dict[AnomalyType, AnomalySeverity]:
    base: dict[str, object] = {"now": NOW}
    found = detect_anomalies(AnomalyInputs(**(base | kw)))  # type: ignore[arg-type]
    return {a.kind: a.severity for a in found}


def test_only_plant_care_anomalies_exist() -> None:
    """Sensor health is the user's business (D-069)."""
    assert {t.value for t in AnomalyType} == {"wet_too_long", "weak_watering"}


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
    (found,) = detect_anomalies(AnomalyInputs(NOW, cycle_start=start, rises=weak))
    assert found.kind is AnomalyType.WEAK_WATERING and dict(found.details) == {
        "rise": 6,
        "usual": 20,
    }
    assert kinds(cycle_start=start, rises=(*usual, WateringRise(start, 15.0))) == {}
    assert kinds(cycle_start=start, rises=weak[-3:]) == {}  # too little history
    # The running cycle began with a manual watering, not this detection.
    assert kinds(cycle_start=NOW - timedelta(days=2), rises=weak) == {}


def test_switched_off_anomalies_are_not_reported() -> None:
    wet = AnomalyInputs(NOW, cycle_start=NOW - timedelta(days=15), cycle_plateau=40.0, level=39.0)
    assert detect_anomalies(wet, enabled=frozenset({AnomalyType.WEAK_WATERING})) == []
    assert len(detect_anomalies(wet, enabled=frozenset({AnomalyType.WET_TOO_LONG}))) == 1
