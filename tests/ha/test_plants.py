"""Plant lifecycle: entities, status, events, todo, restart and archiving."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.todo import TodoItemStatus
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.soil_mate.const import DOMAIN, EVENT_RECORDED

from .conftest import FakeSensor, plant_subentry


def entity(hass: HomeAssistant, entry: MockConfigEntry, plant_id: str, key: str) -> str:
    entity_id = er.async_get(hass).async_get_entity_id(
        key.split(":", maxsplit=1)[0], DOMAIN, f"{plant_id}_{key.split(':')[1]}"
    )
    assert entity_id, key
    return entity_id


async def setup(hass: HomeAssistant, entry: MockConfigEntry) -> None:
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()


async def todo_items(hass: HomeAssistant) -> list[dict]:
    todo_id = next(s.entity_id for s in hass.states.async_all("todo"))
    result = await hass.services.async_call(
        "todo", "get_items", {}, target={"entity_id": todo_id}, blocking=True, return_response=True
    )
    return result[todo_id]["items"]  # type: ignore[index]


async def test_plant_entities_and_ok_status(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
) -> None:
    probe = make_sensor("a1", moisture="40")
    entry = make_entry(
        plant_subentry(
            "Peace lily", sensors={"soil_moisture": probe.entities["moisture"]}, subentry_id="p1"
        )
    )
    await setup(hass, entry)
    assert entry.state is ConfigEntryState.LOADED

    status = hass.states.get(entity(hass, entry, "p1", "sensor:status"))
    assert status and status.state == "ok"
    assert status.attributes["species"] == "Spathiphyllum"
    assert status.attributes["threshold"] == 25.0  # keep_moist fallback
    assert status.attributes["threshold_kind"] == "fallback"
    assert (
        hass.states.get(entity(hass, entry, "p1", "binary_sensor:needs_attention")).state == "off"
    )
    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, "p1"), entry.entry_id)
    assert device and device.name == "Peace lily"
    ent = er.async_get(hass).async_get(entity(hass, entry, "p1", "sensor:status"))
    assert ent and ent.config_subentry_id == "p1"
    assert await todo_items(hass) == []


async def test_safety_floor_water_now_survives_restart(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
) -> None:
    """Owner feedback (D-035): 14 % for a keep-moist plant is "water now", also while learning."""
    freezer.move_to("2026-11-30 10:00:00+00:00")
    probe = make_sensor("a1", moisture="40")
    entry = make_entry(
        plant_subentry(
            "Peace lily", sensors={"soil_moisture": probe.entities["moisture"]}, subentry_id="p1"
        )
    )
    await setup(hass, entry)
    status_id = entity(hass, entry, "p1", "sensor:status")

    hass.states.async_set(
        probe.entities["moisture"], "14", {"device_class": "moisture", "unit_of_measurement": "%"}
    )
    freezer.tick(timedelta(seconds=120))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(status_id).state == "check_soil"
    assert hass.states.get(status_id).attributes["water_now_below"] == 15.0

    # The time below the floor is persisted, so a restart does not restart the confirmation.
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    freezer.tick(timedelta(minutes=61))
    hass.states.async_set(
        probe.entities["moisture"],
        "14",
        {"device_class": "moisture", "unit_of_measurement": "%"},
        force_update=True,
    )
    freezer.tick(timedelta(minutes=31))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    status = hass.states.get(status_id)
    assert status.state == "water_now" and status.attributes["reasons"] == ["below_safety_floor"]
    items = await todo_items(hass)
    assert len(items) == 1 and items[0]["summary"].endswith(": Peace lily")
    assert items[0]["uid"].startswith("plant:p1:water:")


async def test_low_moisture_check_soil_task_lifecycle(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
) -> None:
    freezer.move_to("2026-11-30 10:00:00+00:00")
    probe = make_sensor("a1", moisture="40")
    entry = make_entry(
        plant_subentry(
            "Peace lily", sensors={"soil_moisture": probe.entities["moisture"]}, subentry_id="p1"
        )
    )
    await setup(hass, entry)

    hass.states.async_set(
        probe.entities["moisture"], "12", {"device_class": "moisture", "unit_of_measurement": "%"}
    )
    freezer.tick(timedelta(seconds=120))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(entity(hass, entry, "p1", "sensor:status")).state == "check_soil"
    items = await todo_items(hass)
    assert len(items) == 1 and items[0]["summary"] == "Check the soil with a finger: Peace lily"
    todo_id = next(s.entity_id for s in hass.states.async_all("todo"))
    assert hass.states.get(todo_id).state == "1"

    # Check it off: it must not come back, also after a restart.
    await hass.services.async_call(
        "todo",
        "update_item",
        {"item": items[0]["uid"], "status": TodoItemStatus.COMPLETED},
        target={"entity_id": todo_id},
        blocking=True,
    )
    assert await todo_items(hass) == []
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert await todo_items(hass) == []

    # Recording a watering alone does not reopen it (the sensor will follow).
    button = entity(hass, entry, "p1", "button:mark_watered")
    await hass.services.async_call("button", "press", target={"entity_id": button}, blocking=True)
    assert await todo_items(hass) == []
    # Wet soil ends the dry spell; the next dry spell is a new occurrence, even without the button.
    for value in ("45", "12"):
        hass.states.async_set(
            probe.entities["moisture"],
            value,
            {"device_class": "moisture", "unit_of_measurement": "%"},
        )
        freezer.tick(timedelta(hours=2))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
    items = await todo_items(hass)
    assert len(items) == 1
    # Deleting a generated task snoozes it until tomorrow.
    await hass.services.async_call(
        "todo",
        "remove_item",
        {"item": [items[0]["uid"]]},
        target={"entity_id": todo_id},
        blocking=True,
    )
    assert await todo_items(hass) == []
    freezer.move_to("2026-12-01 10:00:00+00:00")
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    hass.states.async_set(
        probe.entities["moisture"], "11", {"device_class": "moisture", "unit_of_measurement": "%"}
    )
    freezer.tick(timedelta(seconds=120))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert len(await todo_items(hass)) == 1


async def test_stale_sensor_reports_check_sensor(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
) -> None:
    freezer.move_to("2026-11-30 10:00:00+00:00")
    probe = make_sensor("a1", moisture="40")
    entry = make_entry(
        plant_subentry(
            "Fig",
            species_id="ficus_lyrata",
            sensors={"soil_moisture": probe.entities["moisture"]},
            subentry_id="p1",
        )
    )
    await setup(hass, entry)
    freezer.tick(timedelta(hours=13))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(entity(hass, entry, "p1", "sensor:status")).state == "check_sensor"
    hass.states.async_set(probe.entities["moisture"], "unavailable")
    freezer.tick(timedelta(seconds=120))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(entity(hass, entry, "p1", "binary_sensor:needs_attention")).state == "on"


async def test_no_check_sensor_right_after_restart(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
) -> None:
    """Sensors restore their value a moment after Soil Mate starts: no false sensor alarm."""
    freezer.move_to("2026-11-30 10:00:00+00:00")
    probe = make_sensor("a1", moisture="unavailable")
    entry = make_entry(
        plant_subentry(
            "Fig", sensors={"soil_moisture": probe.entities["moisture"]}, subentry_id="p1"
        )
    )
    await setup(hass, entry)
    status = hass.states.get(entity(hass, entry, "p1", "sensor:status"))
    assert status.state == "ok" and status.attributes["reasons"] == ["waiting_for_data"]
    assert await todo_items(hass) == []
    # Still nothing after the stale period: now it is a sensor problem.
    freezer.tick(timedelta(hours=13))
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert hass.states.get(entity(hass, entry, "p1", "sensor:status")).state == "check_sensor"


async def test_all_plant_entity_ids_include_the_area(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
) -> None:
    """The device has its area before its entities exist: one naming scheme for all (D-044)."""
    area = ar.async_get(hass).async_get_or_create("Sunroom")
    probe = make_sensor("a1")
    entry = make_entry(
        plant_subentry(
            "Lily",
            sensors={"soil_moisture": probe.entities["moisture"]},
            subentry_id="p1",
            area_id=area.id,
        )
    )
    await setup(hass, entry)
    ids = [
        e.entity_id
        for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
        if e.config_subentry_id == "p1"
    ]
    assert len(ids) >= 9
    assert all(i.split(".", 1)[1].startswith("sunroom_lily_") for i in ids), ids
    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, "p1"), entry.entry_id)
    assert device and device.area_id == area.id


async def test_task_texts_follow_the_language_option(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
) -> None:
    """To-do texts are shared by everyone, so their language is an option (default: HA's)."""
    assert hass.config.language == "en"
    probe = make_sensor("a1", moisture="12")
    entry = make_entry(
        plant_subentry(
            "Lily", sensors={"soil_moisture": probe.entities["moisture"]}, subentry_id="p1"
        ),
        options={"stale_hours": 12, "check_unassigned_sensors": True, "task_language": "pl"},
    )
    await setup(hass, entry)
    (item,) = await todo_items(hass)
    assert item["summary"] == "Sprawdź ziemię palcem: Lily"
    hass.config_entries.async_update_entry(
        entry, options=entry.options | {"task_language": "system"}
    )
    await hass.async_block_till_done()
    (item,) = await todo_items(hass)
    assert item["summary"] == "Check the soil with a finger: Lily"


async def test_buttons_record_events_with_merge(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
) -> None:
    probe = make_sensor("a1")
    entry = make_entry(
        plant_subentry(
            "Pilea",
            species_id="pilea_peperomioides",
            sensors={"soil_moisture": probe.entities["moisture"]},
            subentry_id="p1",
        )
    )
    await setup(hass, entry)
    fired = []
    hass.bus.async_listen(EVENT_RECORDED, fired.append)
    await hass.services.async_call(
        "button",
        "press",
        target={"entity_id": entity(hass, entry, "p1", "button:mark_fertilized")},
        blocking=True,
    )
    await hass.async_block_till_done()
    last = hass.states.get(entity(hass, entry, "p1", "sensor:last_fertilized"))
    assert last and last.state != "unknown" and last.attributes["source"] == "button"
    assert fired and fired[0].data["event_type"] == "fertilizing"


async def test_services(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
) -> None:
    probe = make_sensor("a1", moisture="12")
    entry = make_entry(
        plant_subentry(
            "Pilea",
            species_id="pilea_peperomioides",
            sensors={"soil_moisture": probe.entities["moisture"]},
            subentry_id="p1",
        )
    )
    await setup(hass, entry)
    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, "p1"), entry.entry_id)
    assert device

    when = dt_util.now() - timedelta(hours=3)
    resp = await hass.services.async_call(
        DOMAIN,
        "record_event",
        {
            "plant": device.id,
            "event_type": "watering",
            "at": when.isoformat(),
            "note": "half a can",
        },
        blocking=True,
        return_response=True,
    )
    event_id = resp["event"]["event_id"]  # type: ignore[index]
    assert resp["event"]["note"] == "half a can"  # type: ignore[index]
    resp = await hass.services.async_call(
        DOMAIN,
        "update_event",
        {"event_id": event_id, "note": "full can"},
        blocking=True,
        return_response=True,
    )
    assert resp["event"]["note"] == "full can"  # type: ignore[index]

    status = await hass.services.async_call(
        DOMAIN, "get_status", {}, blocking=True, return_response=True
    )
    plant = status["plants"][0]  # type: ignore[index]
    assert plant["name"] == "Pilea" and plant["status"] == "check_soil" and plant["last_watered"]
    assert plant["tasks"][0]["type"] == "check_soil"

    tomorrow = (dt_util.now() + timedelta(days=2)).date().isoformat()
    resp = await hass.services.async_call(
        DOMAIN,
        "snooze_task",
        {"plant": device.id, "task_type": "check_soil", "until": tomorrow},
        blocking=True,
        return_response=True,
    )
    assert resp == {"snoozed": 1}
    assert await todo_items(hass) == []

    await hass.services.async_call(DOMAIN, "delete_event", {"event_id": event_id}, blocking=True)
    status = await hass.services.async_call(
        DOMAIN, "get_status", {"plant": device.id}, blocking=True, return_response=True
    )
    assert status["plants"][0]["last_watered"] is None  # type: ignore[index]

    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(DOMAIN, "delete_event", {"event_id": "nope"}, blocking=True)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN,
            "record_event",
            {"plant": probe.device_id, "event_type": "watering"},
            blocking=True,
        )
    future = (dt_util.now() + timedelta(hours=2)).isoformat()
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN,
            "record_event",
            {"plant": device.id, "event_type": "watering", "at": future},
            blocking=True,
        )
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN,
            "snooze_task",
            {
                "plant": device.id,
                "task_type": "check_soil",
                "until": dt_util.now().date().isoformat(),
            },
            blocking=True,
        )


async def test_user_todo_items(
    hass: HomeAssistant, make_entry: Callable[..., MockConfigEntry]
) -> None:
    entry = make_entry()
    await setup(hass, entry)
    todo_id = next(s.entity_id for s in hass.states.async_all("todo"))
    await hass.services.async_call(
        "todo",
        "add_item",
        {"item": "Buy soil", "due_date": "2026-12-05"},
        target={"entity_id": todo_id},
        blocking=True,
    )
    items = await todo_items(hass)
    assert items[0]["summary"] == "Buy soil" and items[0]["due"] == "2026-12-05"
    await hass.services.async_call(
        "todo",
        "update_item",
        {"item": items[0]["uid"], "status": "completed", "description": "done"},
        target={"entity_id": todo_id},
        blocking=True,
    )
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    items = await todo_items(hass)
    assert items[0]["status"] == "completed"
    await hass.services.async_call(
        "todo",
        "remove_item",
        {"item": [items[0]["uid"]]},
        target={"entity_id": todo_id},
        blocking=True,
    )
    assert await todo_items(hass) == []


async def test_archive_disables_device_and_hides_tasks(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
) -> None:
    probe = make_sensor("a1", moisture="5")
    entry = make_entry(
        plant_subentry(
            "Old", sensors={"soil_moisture": probe.entities["moisture"]}, subentry_id="p1"
        )
    )
    await setup(hass, entry)
    assert len(await todo_items(hass)) == 1
    subentry = entry.subentries["p1"]
    hass.config_entries.async_update_subentry(
        entry, subentry, data=subentry.data | {"archived": True}
    )
    await hass.async_block_till_done()
    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, "p1"), entry.entry_id)
    assert device and device.disabled_by is dr.DeviceEntryDisabler.INTEGRATION
    assert await todo_items(hass) == []
    hass.config_entries.async_update_subentry(
        entry, entry.subentries["p1"], data=subentry.data | {"archived": False}
    )
    await hass.async_block_till_done()
    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, "p1"), entry.entry_id)
    assert device and device.disabled_by is None


async def test_removing_plant_forgets_its_data(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
) -> None:
    probe = make_sensor("a1")
    entry = make_entry(
        plant_subentry(
            "Gone", sensors={"soil_moisture": probe.entities["moisture"]}, subentry_id="p1"
        )
    )
    await setup(hass, entry)
    await hass.services.async_call(
        "button",
        "press",
        target={"entity_id": entity(hass, entry, "p1", "button:mark_watered")},
        blocking=True,
    )
    hass.config_entries.async_remove_subentry(entry, "p1")
    await hass.async_block_till_done()
    manager = entry.runtime_data.manager
    assert "p1" not in manager.store.plants
    assert all(a.end is not None for a in manager.store.assignments)
    assert dr.async_get(hass).async_get_device_by_identifier((DOMAIN, "p1"), entry.entry_id) is None


async def test_unload_and_remove(
    hass: HomeAssistant, make_entry: Callable[..., MockConfigEntry], hass_storage: dict
) -> None:
    entry = make_entry(plant_subentry("No sensor", subentry_id="p1"))
    await setup(hass, entry)
    # A plant without a soil sensor works on an estimate (D-047): fine right after adding.
    assert hass.states.get(entity(hass, entry, "p1", "sensor:status")).state == "ok"
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert f"{DOMAIN}.{entry.entry_id}" in hass_storage
    await hass.config_entries.async_remove(entry.entry_id)
    await hass.async_block_till_done()
    assert f"{DOMAIN}.{entry.entry_id}" not in hass_storage


async def test_events_survive_immediate_restart(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
) -> None:
    probe = make_sensor("a1")
    entry = make_entry(
        plant_subentry(
            "Pilea",
            species_id="pilea_peperomioides",
            sensors={"soil_moisture": probe.entities["moisture"]},
            subentry_id="p1",
        )
    )
    await setup(hass, entry)
    await hass.services.async_call(
        "button",
        "press",
        target={"entity_id": entity(hass, entry, "p1", "button:mark_watered")},
        blocking=True,
    )
    # Reload right away, before the delayed save would have fired.
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get(entity(hass, entry, "p1", "sensor:last_watered")).state not in (
        "unknown",
        "unavailable",
    )
    assert len(entry.runtime_data.manager.events("p1")) == 1


async def test_water_task_says_reading_level_and_since_when(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
) -> None:
    """UX review of v0.6.0: "Water: Peace lily" had no description at all."""
    await hass.config.async_update(time_zone="Europe/Warsaw")
    freezer.move_to("2026-11-30 10:24:00+00:00")
    probe = make_sensor("a1", moisture="12")
    entry = make_entry(
        plant_subentry(
            "Skrzydłokwiat",
            sensors={"soil_moisture": probe.entities["moisture"]},
            subentry_id="p1",
        ),
        options={"stale_hours": 12, "check_unassigned_sensors": False, "task_language": "pl"},
    )
    await setup(hass, entry)
    attrs = {"device_class": "moisture", "unit_of_measurement": "%"}
    for _ in range(3):  # below the 15 % floor of a keep-moist plant for more than an hour
        freezer.tick(timedelta(minutes=35))
        hass.states.async_set(probe.entities["moisture"], "12", attrs, force_update=True)
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
    [item] = await todo_items(hass)
    assert item["summary"] == "Podlej: Skrzydłokwiat"
    assert item["due"] == "2026-11-30"
    assert item["description"].startswith(
        "Wilgotność ziemi 12%, poniżej minimum bezpieczeństwa 15%; sucho od 30.11, 11:24."
    )


async def test_plant_shows_soil_moisture_and_days_to_watering(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
) -> None:
    """UX review of v0.6.0: the reading was only on the sensor's own device."""
    freezer.move_to("2026-11-30 10:00:00+00:00")
    probe = make_sensor("a1", moisture="31")
    entry = make_entry(
        plant_subentry(
            "Fig",
            species_id="ficus_lyrata",
            sensors={"soil_moisture": probe.entities["moisture"]},
            subentry_id="p1",
        ),
        plant_subentry("Snake plant", species_id="dracaena_trifasciata", subentry_id="p2"),
    )
    await setup(hass, entry)
    moisture_id = entity(hass, entry, "p1", "sensor:soil_moisture")
    state = hass.states.get(moisture_id)
    assert state.state == "31.0" and state.attributes["unit_of_measurement"] == "%"
    assert "state_class" not in state.attributes  # the sensor's own entity keeps the statistics
    days = hass.states.get(entity(hass, entry, "p2", "sensor:days_to_watering"))
    assert days.state.isdigit()  # estimate for a plant without a sensor
    assert er.async_get(hass).async_get_entity_id("sensor", DOMAIN, "p2_soil_moisture") is None

    # Flickering by up to a point is not a new state; a real change is.
    changes: list[str] = []
    hass.bus.async_listen(
        "state_changed",
        lambda e: (
            changes.append(e.data["entity_id"]) if e.data["entity_id"] == moisture_id else None
        ),
    )
    attrs = {"device_class": "moisture", "unit_of_measurement": "%"}
    for value in ("31.5", "30", "31", "29"):
        hass.states.async_set(probe.entities["moisture"], value, attrs)
        freezer.tick(timedelta(seconds=120))
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
    assert changes == [moisture_id] and hass.states.get(moisture_id).state == "29.0"
