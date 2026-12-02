"""Upgrades from 0.7: options, plant data and stored data of removed features go away.

D-075 (sensor checks) and D-081 (to-do list and snoozing).
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry

from custom_components.soil_mate.const import DOMAIN

from .conftest import FakeSensor, plant_subentry

OLD_OPTIONS = {
    "stale_hours": 12,
    "check_unassigned_sensors": True,
    "battery_low": 10,
    "anomalies": ["sensor_silent", "wet_too_long", "forecast_off", "low_battery"],
    "calendar_days": 10,
}


async def test_entry_options_and_plant_sensors_are_migrated(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
) -> None:
    probe = make_sensor("a1")
    entry = make_entry(
        plant_subentry(
            "Lily",
            sensors={
                "soil_moisture": probe.entities["moisture"],
                "battery": probe.entities["battery"],
            },
            subentry_id="p1",
        ),
        options=OLD_OPTIONS,
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert (entry.version, entry.minor_version) == (1, 4)
    assert entry.options == {"anomalies": ["wet_too_long"], "calendar_days": 10}
    assert entry.subentries["p1"].data["sensors"] == {"soil_moisture": probe.entities["moisture"]}


async def test_stored_data_of_removed_features_is_dropped(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    hass_storage: dict[str, Any],
) -> None:
    probe = make_sensor("a1", moisture="40")
    entry = make_entry(
        plant_subentry(
            "Lily", sensors={"soil_moisture": probe.entities["moisture"]}, subentry_id="p1"
        )
    )
    kept_task = "plant:p1:water:cycle-2026-11-20T08:00"
    gone = ("plant:p1:check_sensor:2026-11-29", "plant:p1:check_soil:silent-2026-11-29")
    state = {"key": "x", "status": "done", "completed_at": "2026-11-29T10:00:00+00:00"}
    hass_storage[f"{DOMAIN}.{entry.entry_id}"] = {
        "version": 1,
        "minor_version": 2,
        "key": f"{DOMAIN}.{entry.entry_id}",
        "data": {
            "plants": {
                "p1": {
                    "events": [],
                    "tasks": {k: state | {"key": k} for k in (kept_task, *gone)},
                    "forecast_log": [
                        {"made_at": "2026-11-28T10:00:00+00:00", "due": "2026-12-01T10:00:00+00:00"}
                    ],
                    "log_cycle": "2026-11-20T08:00:00+00:00",
                    "announced": {
                        "anomaly:low_battery:low": "2026-11-29",
                        "anomaly:sensor_silent:never": "2026-11-29",
                        "anomaly:wet_too_long:2026-11-18T10:00": "2026-11-29",
                        f"task:{gone[0]}": "2026-11-29",
                        f"task:{kept_task}": "2026-11-29",
                    },
                }
            },
            "assignments": [
                {
                    "plant_id": "p1",
                    "role": role,
                    "entity_id": probe.entities[key],
                    "start": "2026-11-01T00:00:00+00:00",
                    "end": None,
                }
                for role, key in (("soil_moisture", "moisture"), ("battery", "battery"))
            ],
            "user_items": [],
            "summary": {},
        },
    }
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    stored = hass_storage[f"{DOMAIN}.{entry.entry_id}"]
    assert stored["minor_version"] == 4
    plant = stored["data"]["plants"]["p1"]
    assert "forecast_log" not in plant and "log_cycle" not in plant
    assert set(plant["tasks"]) == {kept_task}
    assert set(plant["announced"]) >= {
        "anomaly:wet_too_long:2026-11-18T10:00",
        f"task:{kept_task}",
    }
    assert not any(
        k.startswith(("anomaly:low_battery", "anomaly:sensor_silent", f"task:{gone[0]}"))
        for k in plant["announced"]
    )
    assert [a["role"] for a in stored["data"]["assignments"]] == ["soil_moisture"]


async def test_todo_list_user_items_and_snoozes_are_removed(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    hass_storage: dict[str, Any],
) -> None:
    probe = make_sensor("a1", moisture="5")
    entry = make_entry(
        plant_subentry(
            "Lily", sensors={"soil_moisture": probe.entities["moisture"]}, subentry_id="p1"
        )
    )
    registry = er.async_get(hass)
    todo = registry.async_get_or_create(
        "todo", DOMAIN, f"{entry.entry_id}_tasks", config_entry=entry
    )
    seen = {"last_seen": dt_util.now().date().isoformat()}
    done = seen | {"status": "done", "completed_at": "2026-11-29T10:00:00+00:00"}
    snoozed = seen | {"status": "open", "snoozed_until": "2099-01-01", "snoozed_severity": 3}
    hass_storage[f"{DOMAIN}.{entry.entry_id}"] = {
        "version": 1,
        "minor_version": 3,
        "key": f"{DOMAIN}.{entry.entry_id}",
        "data": {
            "plants": {
                "p1": {
                    "events": [],
                    "tasks": {
                        "plant:p1:fertilize:2026-11-01": done
                        | {"key": "plant:p1:fertilize:2026-11-01"},
                        "plant:p1:water:old": snoozed | {"key": "plant:p1:water:old"},
                    },
                }
            },
            "assignments": [],
            "user_items": [{"uid": "u1", "summary": "Buy soil", "status": "needs_action"}],
            "summary": {},
        },
    }
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    assert registry.async_get(todo.entity_id) is None
    assert not hass.states.async_all("todo")
    await entry.runtime_data.manager.store.async_save()
    stored = hass_storage[f"{DOMAIN}.{entry.entry_id}"]
    assert stored["minor_version"] == 4 and "user_items" not in stored["data"]
    tasks = stored["data"]["plants"]["p1"]["tasks"]
    assert tasks["plant:p1:fertilize:2026-11-01"]["status"] == "done"
    assert not any("snoozed_until" in s or "snoozed_severity" in s for s in tasks.values())


async def test_done_room_tasks_of_080_stay_done_for_each_plant(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    hass_storage: dict[str, Any],
) -> None:
    """D-084: room tasks are gone; a room's mite check done in 0.8 must not come back as one
    task per plant after the upgrade."""
    probe, other = make_sensor("a1", moisture="40"), make_sensor("b2", moisture="40")
    humidity = "sensor.room_humidity"
    entry = make_entry(
        plant_subentry(
            "Fig",
            sensors={"soil_moisture": probe.entities["moisture"], "air_humidity": humidity},
            subentry_id="p1",
        ),
        plant_subentry(
            "Lily",
            sensors={"soil_moisture": other.entities["moisture"], "air_humidity": humidity},
            subentry_id="p2",
        ),
    )
    stamp = "2026-11-30T09:00+00:00"
    room_key = f"room:check_pests:{humidity}:spider_mites-{stamp}"
    done = {
        "key": room_key,
        "status": "done",
        "completed_at": "2026-11-30T10:00:00+00:00",
        "last_seen": dt_util.now().date().isoformat(),
    }
    hass_storage[f"{DOMAIN}.{entry.entry_id}"] = {
        "version": 1,
        "minor_version": 4,
        "key": f"{DOMAIN}.{entry.entry_id}",
        "data": {
            "plants": {"p1": {"events": [], "tasks": {room_key: done}}},
            "assignments": [],
            "summary": {},
        },
    }
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await entry.runtime_data.manager.store.async_save()
    plants = hass_storage[f"{DOMAIN}.{entry.entry_id}"]["data"]["plants"]
    for plant_id in ("p1", "p2"):
        tasks = plants[plant_id]["tasks"]
        assert not any(k.startswith("room:") for k in tasks)
        [(key, state)] = [(k, s) for k, s in tasks.items() if ":check_pests:" in k]
        assert key.startswith(f"plant:{plant_id}:check_pests:spider_mites-p")
        assert state["status"] == "done"
