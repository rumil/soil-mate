"""Checking a task off in Home Assistant clears the status it set and "needs attention" (D-092)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from .conftest import FakeSensor, plant_subentry
from .test_plants import complete_task, entity, open_tasks, setup

MOISTURE = {"device_class": "moisture", "unit_of_measurement": "%"}


async def _later(hass: HomeAssistant, freezer: FrozenDateTimeFactory, hours: float) -> None:
    freezer.tick(timedelta(hours=hours))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()


async def test_checked_soil_clears_status_and_attention_until_the_next_dry_spell(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
) -> None:
    freezer.move_to("2026-11-30 10:00:00+00:00")
    probe = make_sensor("a1", moisture="12")
    entry = make_entry(
        plant_subentry(
            "Dracaena",
            species_id="dracaena_fragrans",
            sensors={"soil_moisture": probe.entities["moisture"]},
            subentry_id="p1",
        )
    )
    await setup(hass, entry)
    status_id = entity(hass, entry, "p1", "sensor:status")
    attention_id = entity(hass, entry, "p1", "binary_sensor:needs_attention")
    assert hass.states.get(status_id).state == "check_soil"
    assert hass.states.get(attention_id).state == "on"
    (task,) = await open_tasks(hass)

    await complete_task(hass, task["key"])
    status = hass.states.get(status_id)
    assert status.state == "ok" and status.attributes["reasons"] == ["below_fallback_level"]
    assert hass.states.get(attention_id).state == "off"
    assert await open_tasks(hass) == []
    response = await hass.services.async_call(
        "soil_mate", "get_status", {}, blocking=True, return_response=True
    )
    assert response["plants"][0]["status"] == "ok"  # type: ignore[index]

    # Still dry a few hours later and after a restart: the check stays done.
    await _later(hass, freezer, 5)
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(status_id).state == "ok"
    assert hass.states.get(attention_id).state == "off"

    # Watered, then dry again: a new dry spell asks again.
    hass.states.async_set(probe.entities["moisture"], "40", MOISTURE)
    await _later(hass, freezer, 0.05)
    hass.states.async_set(probe.entities["moisture"], "12", MOISTURE)
    await _later(hass, freezer, 0.05)
    assert hass.states.get(status_id).state == "check_soil"
    assert hass.states.get(attention_id).state == "on"
    (again,) = await open_tasks(hass)
    assert again["key"] != task["key"]
