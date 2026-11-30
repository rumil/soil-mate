"""Sensor assignment history."""

from datetime import UTC, datetime, timedelta

from custom_components.soil_mate.core.assignments import (
    Assignment,
    Role,
    apply,
    close_all,
    current,
    owner_at,
    shared_soil_sensors,
)

T0 = datetime(2026, 10, 1, tzinfo=UTC)
T1 = T0 + timedelta(days=10)


def test_apply_opens_and_closes_periods() -> None:
    history, changed = apply(
        [], "p1", {Role.SOIL_MOISTURE: "sensor.a", Role.CONDUCTIVITY: "sensor.c"}, T0
    )
    assert changed == {Role.SOIL_MOISTURE, Role.CONDUCTIVITY}
    history, changed = apply(history, "p1", {Role.SOIL_MOISTURE: "sensor.b"}, T1)
    assert changed == {Role.SOIL_MOISTURE}
    assert current(history, "p1") == {Role.SOIL_MOISTURE: "sensor.b", Role.CONDUCTIVITY: "sensor.c"}
    assert owner_at(history, "sensor.a", Role.SOIL_MOISTURE, T0 + timedelta(days=1)) == "p1"
    assert owner_at(history, "sensor.a", Role.SOIL_MOISTURE, T1) is None


def test_unchanged_and_unassign() -> None:
    history, _ = apply([], "p1", {Role.SOIL_MOISTURE: "sensor.a"}, T0)
    same, changed = apply(history, "p1", {Role.SOIL_MOISTURE: "sensor.a"}, T1)
    assert changed == set() and same == history
    removed, changed = apply(history, "p1", {Role.SOIL_MOISTURE: None}, T1)
    assert changed == {Role.SOIL_MOISTURE} and current(removed, "p1") == {}


def test_sensor_moves_between_plants() -> None:
    history, _ = apply([], "p1", {Role.SOIL_MOISTURE: "sensor.a"}, T0)
    history, _ = apply(history, "p1", {Role.SOIL_MOISTURE: None}, T1)
    history, _ = apply(history, "p2", {Role.SOIL_MOISTURE: "sensor.a"}, T1)
    assert owner_at(history, "sensor.a", Role.SOIL_MOISTURE, T0) == "p1"
    assert owner_at(history, "sensor.a", Role.SOIL_MOISTURE, T1) == "p2"


def test_close_all_and_roundtrip() -> None:
    history, _ = apply([], "p1", {Role.SOIL_MOISTURE: "sensor.a"}, T0)
    closed = close_all(history, "p1", T1)
    assert current(closed, "p1") == {}
    assert Assignment.from_dict(closed[0].as_dict()) == closed[0]


def test_shared_soil_sensors() -> None:
    by_plant = {
        "p1": {Role.SOIL_MOISTURE: "sensor.a"},
        "p2": {Role.SOIL_MOISTURE: "sensor.a"},
        "p3": {Role.SOIL_MOISTURE: "sensor.b"},
        "p4": {},
    }
    assert shared_soil_sensors(by_plant) == {"sensor.a": ["p1", "p2"]}
