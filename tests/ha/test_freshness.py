"""Soil sensor freshness judged per device, not per entity (D-065).

Passive BLE platforms (xiaomi_ble) write a state only when the value changes, so a soil reading
that holds steady looks silent although the device keeps reporting its other values.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.soil_mate.core.anomalies import AnomalyType

from .conftest import FakeSensor, plant_subentry
from .test_plants import entity, setup

MOISTURE = {"device_class": "moisture", "unit_of_measurement": "%"}
TEMPERATURE = {"device_class": "temperature", "unit_of_measurement": "°C"}


async def _plant(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
) -> tuple[FakeSensor, MockConfigEntry]:
    freezer.move_to("2026-11-30 10:00:00+00:00")
    probe = make_sensor("a1", moisture="20")
    entry = make_entry(
        plant_subentry(
            "Dracaena",
            species_id="dracaena_fragrans",
            sensors={"soil_moisture": probe.entities["moisture"]},
            subentry_id="p1",
        )
    )
    await setup(hass, entry)
    return probe, entry


async def _later(hass: HomeAssistant, freezer: FrozenDateTimeFactory, hours: float) -> None:
    freezer.tick(timedelta(hours=hours))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


def _silent(entry: MockConfigEntry) -> bool:
    data = entry.runtime_data.manager.coordinators["p1"].data
    return any(a.kind is AnomalyType.SENSOR_SILENT for a in data.anomalies)


async def test_steady_moisture_stays_fresh_while_the_device_reports(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
) -> None:
    """Observed in a trial of v0.7: 20 % unchanged for 12 h gave "check the sensor" and a false
    "soil may be dry" estimate, while the same MiFlora kept reporting its temperature."""
    probe, entry = await _plant(hass, make_sensor, make_entry, freezer)
    for _ in range(13):  # the temperature changes every hour, the moisture never
        freezer.tick(timedelta(hours=1))
        hass.states.async_set(
            probe.entities["temperature"], str(20 + freezer.time_to_freeze.hour % 3), TEMPERATURE
        )
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
    status = hass.states.get(entity(hass, entry, "p1", "sensor:status"))
    assert status.state != "check_sensor"
    assert "no_recent_data" not in status.attributes["reasons"]
    assert "estimated_dry" not in status.attributes["reasons"]
    assert status.attributes["freshness"] == "device"
    assert not _silent(entry)
    response = await hass.services.async_call(
        "soil_mate", "get_status", {}, blocking=True, return_response=True
    )
    plant = response["plants"][0]  # type: ignore[index]
    assert plant["freshness"] == "device"
    assert plant["moisture_last_reported"].startswith("2026-11-30T10:00")
    assert plant["device_last_seen"].startswith("2026-11-30T23:00")


async def test_a_silent_device_is_still_reported(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
) -> None:
    _, entry = await _plant(hass, make_sensor, make_entry, freezer)
    await _later(hass, freezer, 13)
    status = hass.states.get(entity(hass, entry, "p1", "sensor:status"))
    assert status.state == "check_sensor" and "no_recent_data" in status.attributes["reasons"]
    assert status.attributes["freshness"] == "moisture"
    assert _silent(entry)


async def test_another_integration_on_the_device_does_not_count(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
) -> None:
    """battery_notes and similar helpers attach entities to the device and update on their own."""
    probe, entry = await _plant(hass, make_sensor, make_entry, freezer)
    notes = MockConfigEntry(domain="battery_notes")
    notes.add_to_hass(hass)
    temperature = er.async_get(hass).async_get(probe.entities["temperature"])
    assert temperature is not None
    helper = er.async_get(hass).async_get_or_create(
        "sensor",
        "battery_notes",
        "a1_battery_type",
        config_entry=notes,
        device_id=temperature.device_id,
    )
    await _later(hass, freezer, 12.9)
    hass.states.async_set(helper.entity_id, "CR2032")
    await _later(hass, freezer, 0.2)
    status = hass.states.get(entity(hass, entry, "p1", "sensor:status"))
    assert status.state == "check_sensor"
    assert _silent(entry)


async def test_moisture_entity_without_a_device_behaves_as_before(
    hass: HomeAssistant,
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
) -> None:
    freezer.move_to("2026-11-30 10:00:00+00:00")
    hass.states.async_set("sensor.loose_moisture", "20", MOISTURE)
    hass.states.async_set("sensor.unrelated", "1")
    entry = make_entry(
        plant_subentry(
            "Dracaena",
            species_id="dracaena_fragrans",
            sensors={"soil_moisture": "sensor.loose_moisture"},
            subentry_id="p1",
        )
    )
    await setup(hass, entry)
    await _later(hass, freezer, 12.9)
    hass.states.async_set("sensor.unrelated", "2")
    await _later(hass, freezer, 0.2)
    status = hass.states.get(entity(hass, entry, "p1", "sensor:status"))
    assert status.state == "check_sensor"
    assert status.attributes["freshness"] == "moisture"


async def test_flickering_reading_with_device_reports_stays_cheap(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
) -> None:
    """The freshness attribute must not flip with every small change of the value."""
    probe, entry = await _plant(hass, make_sensor, make_entry, freezer)
    status_id = entity(hass, entry, "p1", "sensor:status")
    changes: list[str] = []
    hass.bus.async_listen(
        "state_changed",
        lambda e: changes.append(e.data["entity_id"]) if e.data["entity_id"] == status_id else None,
    )
    for step in range(24 * 12):  # a day, a report every 5 minutes
        if step % 2:
            hass.states.async_set(probe.entities["moisture"], str(20 + step % 4 // 2), MOISTURE)
        hass.states.async_set(probe.entities["temperature"], str(20 + step % 3), TEMPERATURE)
        freezer.tick(timedelta(minutes=5))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
    assert len(changes) <= 4, changes
    assert hass.states.get(status_id).attributes["freshness"] == "moisture"
