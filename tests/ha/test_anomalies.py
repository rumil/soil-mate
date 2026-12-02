"""M4 in Home Assistant: anomalies, the silent-sensor estimate, bus events and the event entity."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.soil_mate.const import EVENT_ANOMALY, EVENT_TASK_DUE

from .conftest import FakeSensor, plant_subentry
from .test_plants import entity, setup, todo_items

OPTIONS = {"stale_hours": 12, "check_unassigned_sensors": True}


async def test_low_battery_task_event_entity_and_once_only(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
) -> None:
    freezer.move_to("2026-11-30 10:00:00+00:00")
    probe = make_sensor("a1", moisture="40")
    attrs = {"device_class": "battery", "unit_of_measurement": "%"}
    hass.states.async_set(probe.entities["battery"], "8", attrs)
    anomalies: list = []
    due: list = []
    hass.bus.async_listen(EVENT_ANOMALY, anomalies.append)
    hass.bus.async_listen(EVENT_TASK_DUE, due.append)
    entry = make_entry(
        plant_subentry(
            "Lily",
            sensors={
                "soil_moisture": probe.entities["moisture"],
                "battery": probe.entities["battery"],
            },
            subentry_id="p1",
        ),
        options=OPTIONS,
    )
    await setup(hass, entry)
    (item,) = await todo_items(hass)
    assert item["summary"] == "Check the sensor: Lily"
    assert "battery is at 8 %" in item["description"]
    assert [e.data["anomaly"] for e in anomalies] == ["low_battery"]
    assert anomalies[0].data["severity"] == "warning" and anomalies[0].data["plant"] == "Lily"
    assert [e.data["task_type"] for e in due] == ["check_sensor"]
    activity = next(s for s in hass.states.async_all("event"))
    assert activity.attributes["event_type"] in ("task_due", "anomaly")

    # Further refreshes and a restart announce nothing new.
    hass.states.async_set(
        probe.entities["moisture"],
        "40",
        {"device_class": "moisture", "unit_of_measurement": "%"},
        force_update=True,
    )
    freezer.tick(timedelta(hours=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert len(anomalies) == 1 and len(due) == 1
    # Critical below 5 %: a new episode? No - same "low" episode, still announced once.
    hass.states.async_set(probe.entities["battery"], "3", attrs)
    await hass.async_block_till_done()
    freezer.tick(timedelta(minutes=2))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert len(anomalies) == 1
    status = hass.states.get(entity(hass, entry, "p1", "sensor:status"))
    assert "low_battery" in status.attributes["reasons"]

    # Switched off per plant: no battery task.
    hass.config_entries.async_update_subentry(
        entry,
        entry.subentries["p1"],
        data=entry.subentries["p1"].data | {"anomaly_warnings": False},
    )
    await hass.async_block_till_done()
    assert await todo_items(hass) == []
