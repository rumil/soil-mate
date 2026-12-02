"""Soil Mate reacts to the values it is given (D-069, D-072).

An old reading counts as it is, a missing value keeps the last known level (status and tasks stay),
and a plant with nothing known yet shows "no data" without an alarm or tasks.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from .conftest import FakeSensor, plant_subentry
from .test_plants import entity, open_tasks, setup

MOISTURE = {"device_class": "moisture", "unit_of_measurement": "%"}


async def _plant(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
    moisture: str,
) -> tuple[FakeSensor, MockConfigEntry]:
    freezer.move_to("2026-11-30 10:00:00+00:00")
    probe = make_sensor("a1", moisture=moisture)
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


async def _plant_status(hass: HomeAssistant) -> dict:
    response = await hass.services.async_call(
        "soil_mate", "get_status", {}, blocking=True, return_response=True
    )
    return response["plants"][0]  # type: ignore[index]


async def test_an_old_steady_reading_counts_as_it_is(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
) -> None:
    anomalies = []
    hass.bus.async_listen("soil_mate_anomaly", anomalies.append)
    _, entry = await _plant(hass, make_sensor, make_entry, freezer, "30")
    await _later(hass, freezer, 50)
    status = hass.states.get(entity(hass, entry, "p1", "sensor:status"))
    assert status.state == "ok" and status.attributes["reasons"] == []
    assert "freshness" not in status.attributes
    assert status.attributes.get("no_data_since") is None
    assert await open_tasks(hass) == []
    assert anomalies == []


async def test_a_missing_value_keeps_the_last_level_and_its_task(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
) -> None:
    """A task that is needed stays needed while the sensor has no value (owner's decision)."""
    probe, entry = await _plant(hass, make_sensor, make_entry, freezer, "12")
    status_id = entity(hass, entry, "p1", "sensor:status")
    assert hass.states.get(status_id).state == "check_soil"
    assert len(await open_tasks(hass)) == 1
    hass.states.async_set(probe.entities["moisture"], "unavailable")
    await _later(hass, freezer, 30)
    status = hass.states.get(status_id)
    assert status.state == "check_soil"
    assert status.attributes["no_data_since"].startswith("2026-11-30T10:00")
    assert len(await open_tasks(hass)) == 1
    assert (await _plant_status(hass))["no_data_since"].startswith("2026-11-30T10:00")
    moisture_id = entity(hass, entry, "p1", "sensor:soil_moisture")
    assert hass.states.get(moisture_id).state == "12.0"

    hass.states.async_set(probe.entities["moisture"], "40", MOISTURE)
    await _later(hass, freezer, 0.05)
    status = hass.states.get(status_id)
    assert status.state == "ok" and status.attributes.get("no_data_since") is None
    assert hass.states.get(moisture_id).state == "40.0"


async def test_nothing_known_is_no_data_without_alarm(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
) -> None:
    _, entry = await _plant(hass, make_sensor, make_entry, freezer, "unavailable")
    for hours in (0, 13):
        await _later(hass, freezer, hours)
        status = hass.states.get(entity(hass, entry, "p1", "sensor:status"))
        assert status.state == "no_data" and status.attributes["reasons"] == ["no_data"]
        attention = entity(hass, entry, "p1", "binary_sensor:needs_attention")
        assert hass.states.get(attention).state == "off"
        assert await open_tasks(hass) == []
