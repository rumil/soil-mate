"""Upgrades from 0.7: options, plant data and stored data of removed features go away (D-075)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from homeassistant.core import HomeAssistant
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
    assert (entry.version, entry.minor_version) == (1, 2)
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
    assert stored["minor_version"] == 3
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
