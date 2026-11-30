"""M3 in Home Assistant: routine tasks, scheduled fertilizing, air warnings, calendar."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta

from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.recorder import Recorder
from homeassistant.components.recorder.models import StatisticData, StatisticMetaData
from homeassistant.components.recorder.models.statistics import StatisticMeanType
from homeassistant.components.recorder.statistics import async_import_statistics
from homeassistant.components.todo import TodoItemStatus
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed
from pytest_homeassistant.components.recorder.common import async_wait_recording_done

from custom_components.soil_mate.const import DOMAIN
from custom_components.soil_mate.core import events as ev

from .conftest import FakeSensor, plant_subentry
from .test_plants import entity, setup, todo_items

OPTIONS = {"stale_hours": 12, "check_unassigned_sensors": True}


def _report(hass: HomeAssistant, probe: FakeSensor) -> None:
    """The soil sensor keeps reporting (otherwise the plant would need a sensor check)."""
    hass.states.async_set(
        probe.entities["moisture"],
        "40",
        {"device_class": "moisture", "unit_of_measurement": "%"},
        force_update=True,
    )


async def _complete(hass: HomeAssistant, uid: str) -> None:
    todo_id = next(s.entity_id for s in hass.states.async_all("todo"))
    await hass.services.async_call(
        "todo",
        "update_item",
        {"item": uid, "status": TodoItemStatus.COMPLETED},
        target={"entity_id": todo_id},
        blocking=True,
    )


async def test_routines_due_complete_and_move(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
) -> None:
    freezer.move_to("2026-11-30 10:00:00+00:00")
    probe = make_sensor("a1", moisture="40")
    entry = make_entry(
        plant_subentry(
            "Lily",
            sensors={"soil_moisture": probe.entities["moisture"]},
            subentry_id="p1",
            extra={
                "rotate_days": 14,
                "custom_task_name": "Check for pests",
                "custom_task_days": 7,
            },
        ),
        options=OPTIONS,
    )
    await setup(hass, entry)
    manager = entry.runtime_data.manager
    # Done long ago: due now. Fertilizing (liquid) waits for its season (not in November).
    manager.async_record_event(
        "p1",
        ev.EventType.ROTATING,
        source=ev.EventSource.SERVICE,
        at=dt_util.utcnow() - timedelta(days=20),
    )
    manager.async_record_event(
        "p1",
        ev.EventType.CUSTOM,
        source=ev.EventSource.SERVICE,
        at=dt_util.utcnow() - timedelta(days=8),
        note="Check for pests",
    )
    await hass.async_block_till_done()
    items = {i["summary"]: i for i in await todo_items(hass)}
    assert set(items) == {"Rotate: Lily", "Check for pests: Lily"}
    assert items["Rotate: Lily"]["due"] == "2026-11-24"

    await _complete(hass, items["Check for pests: Lily"]["uid"])
    await _complete(hass, items["Rotate: Lily"]["uid"])
    await hass.async_block_till_done()
    assert await todo_items(hass) == []
    events = manager.events("p1")
    assert any(
        e.event_type is ev.EventType.CUSTOM
        and e.note == "Check for pests"
        and e.at == dt_util.utcnow()
        for e in events
    )
    assert ev.last(events, ev.EventType.ROTATING).at == dt_util.utcnow()  # type: ignore[union-attr]

    # Next rotation two weeks after it was done; the calendar shows it ahead of time.
    calendar_id = next(s.entity_id for s in hass.states.async_all("calendar"))
    result = await hass.services.async_call(
        "calendar",
        "get_events",
        {"start_date_time": "2026-12-01 00:00:00", "end_date_time": "2026-12-20 00:00:00"},
        target={"entity_id": calendar_id},
        blocking=True,
        return_response=True,
    )
    summaries = {(e["summary"], e["start"]) for e in result[calendar_id]["events"]}  # type: ignore[index]
    assert ("Rotate: Lily", "2026-12-14") in summaries
    assert ("Check for pests: Lily", "2026-12-07") in summaries
    upcoming = hass.states.get("sensor.soil_mate_tasks_upcoming")
    assert {i["task"] for i in upcoming.attributes["items"]} >= {"custom"}

    # Global switch off: no routine tasks at all.
    hass.config_entries.async_update_entry(entry, options=OPTIONS | {"routine_tasks": False})
    await hass.async_block_till_done()
    freezer.tick(timedelta(days=30))
    _report(hass, probe)
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert await todo_items(hass) == []


async def test_dry_air_gives_one_task_with_advice_per_episode(
    recorder_mock: Recorder,
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
) -> None:
    freezer.move_to("2026-11-30 10:30:00+00:00")
    probe = make_sensor("a1", moisture="40")
    other = make_sensor("b2", moisture="40")
    area = ar.async_get(hass).async_get_or_create("Living room")
    humidity = (
        er.async_get(hass)
        .async_get_or_create("sensor", "test", "room_humidity", suggested_object_id="room_humidity")
        .entity_id
    )
    er.async_get(hass).async_update_entity(humidity, area_id=area.id)
    hass.states.async_set(humidity, "36", {"device_class": "humidity", "unit_of_measurement": "%"})
    start = dt_util.utcnow().replace(minute=0) - timedelta(days=8)
    async_import_statistics(
        hass,
        StatisticMetaData(
            mean_type=StatisticMeanType.ARITHMETIC,
            has_sum=False,
            name=None,
            source="recorder",
            statistic_id=humidity,
            unit_class=None,
            unit_of_measurement="%",
        ),
        [
            StatisticData(start=start + timedelta(hours=k), mean=36, min=35, max=37)
            for k in range(8 * 24)
        ],
    )
    await async_wait_recording_done(hass)
    entry = make_entry(
        plant_subentry(
            "Anthurium",
            species_id="anthurium_andraeanum",
            sensors={"soil_moisture": probe.entities["moisture"], "air_humidity": humidity},
            subentry_id="p1",
        ),
        plant_subentry(
            "Lily",
            sensors={"soil_moisture": other.entities["moisture"], "air_humidity": humidity},
            subentry_id="p2",
        ),
        options=OPTIONS,
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    status = hass.states.get(entity(hass, entry, "p1", "sensor:status"))
    assert status.state == "air_too_dry" and "air_too_dry" in status.attributes["reasons"]
    assert hass.states.get(entity(hass, entry, "p2", "sensor:status")).state == "air_too_dry"
    # One task for the room, listing what each plant needs (brief 6.6 advice, owner's choice).
    (item,) = await todo_items(hass)
    assert item["summary"] == "Air too dry: Living room"
    assert item["description"].startswith("Air humidity has averaged about 36% for a week.")
    assert "Anthurium (60%); Lily (40%)" in item["description"]

    # Acknowledged once: it does not come back while the air stays dry.
    await _complete(hass, item["uid"])
    freezer.tick(timedelta(days=1))
    _report(hass, probe)
    _report(hass, other)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert await todo_items(hass) == []
    assert hass.states.get(entity(hass, entry, "p1", "sensor:status")).state == "air_too_dry"


async def test_routines_step(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
) -> None:
    probe = make_sensor("a1")
    entry = make_entry(
        plant_subentry(
            "Lily", sensors={"soil_moisture": probe.entities["moisture"]}, subentry_id="p1"
        ),
        options=OPTIONS,
    )
    await setup(hass, entry)
    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, "plant"),
        context={"source": "reconfigure", "subentry_id": "p1"},
    )
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"next_step_id": "routines"}
    )
    assert result["step_id"] == "routines"
    assert result["description_placeholders"]["repot_months"]
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"fertilizing_mode": "long_acting", "custom_task_name": "Pests"}
    )
    assert result["errors"] == {"custom_task_name": "custom_incomplete"}
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {
            "fertilizing_mode": "long_acting",
            "rotate_days": 21,
            "repot_months": 0,
            "air_warnings": False,
        },
    )
    assert result["type"] is FlowResultType.ABORT
    await hass.async_block_till_done()
    plant = entry.runtime_data.manager.plant("p1")
    assert plant.fertilizing_mode == "long_acting" and plant.rotate_days == 21
    assert plant.repot_months == 0 and plant.air_warnings is False
    assert DOMAIN == "soil_mate"
