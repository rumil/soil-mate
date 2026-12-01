"""The notification blueprint is valid and the buttons it creates are handled (brief section 10)."""

from __future__ import annotations

import shutil
from collections.abc import Callable
from datetime import timedelta
from pathlib import Path

import yaml
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.automation.config import (
    AUTOMATION_BLUEPRINT_SCHEMA,
    async_validate_config_item,
)
from homeassistant.components.blueprint.models import Blueprint, BlueprintInputs
from homeassistant.core import Context, HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util.yaml.loader import load_yaml_dict
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.soil_mate.core import events as ev

from .conftest import FakeSensor, plant_subentry
from .test_plants import setup, todo_items

BLUEPRINT = (
    Path(__file__).parents[2] / "blueprints/automation/soil_mate/plant_care_notifications.yaml"
)


async def test_blueprint_is_valid(hass: HomeAssistant) -> None:
    data = load_yaml_dict(str(BLUEPRINT))
    blueprint = Blueprint(data, expected_domain="automation", schema=AUTOMATION_BLUEPRINT_SCHEMA)
    assert blueprint.validate() is None
    assert {"devices", "critical_script", "people", "snooze_button"} <= set(blueprint.inputs)
    inputs = BlueprintInputs(
        blueprint,
        {
            "use_blueprint": {
                "path": "soil_mate/plant_care_notifications.yaml",
                "input": {
                    "devices": ["dev1"],
                    "todo_entity": "todo.soil_mate_plant_tasks",
                    "people": ["person.someone"],
                },
            }
        },
    )
    inputs.validate()
    config = inputs.async_substitute()
    config["id"] = "test"
    validated = await async_validate_config_item(hass, "test", config)
    assert validated is not None and validated.validation_error is None
    raw = BLUEPRINT.read_text(encoding="utf-8")
    assert "soil_mate.get_status" in raw and "soil_mate_anomaly" in raw
    assert "uid" not in raw  # buttons come ready from Soil Mate, no parsing of task keys
    yaml.safe_load(raw.replace("!input", ""))  # plain YAML apart from the input tags


async def test_notification_buttons_record_who_tapped(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
) -> None:
    probe = make_sensor("a1", moisture="12")
    entry = make_entry(
        plant_subentry(
            "Lily", sensors={"soil_moisture": probe.entities["moisture"]}, subentry_id="p1"
        ),
        plant_subentry("Snake", species_id="dracaena_trifasciata", subentry_id="p2"),
    )
    await setup(hass, entry)
    (item,) = await todo_items(hass)
    hass.bus.async_fire(
        "mobile_app_notification_action",
        {"action": f"SOIL_MATE_DONE::{item['uid']}"},
        context=Context(user_id="phone-user"),
    )
    await hass.async_block_till_done()
    assert await todo_items(hass) == []
    state = entry.runtime_data.manager.task_states("p1")[item["uid"]]
    assert state.completed_by == "phone-user"
    # Unknown or stale actions are ignored.
    hass.bus.async_fire("mobile_app_notification_action", {"action": "SOIL_MATE_DONE::gone"})
    hass.bus.async_fire("mobile_app_notification_action", {"action": "OTHER"})
    await hass.async_block_till_done()
    assert ev.last(entry.runtime_data.manager.events("p2"), ev.EventType.WATERING) is None


async def test_get_status_lists_tasks_with_ready_buttons(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
) -> None:
    """UX review of v0.6.0: automations built button ids from internal task keys (D-063)."""
    freezer.move_to("2026-11-30 10:00:00+00:00")
    probe = make_sensor("a1", moisture="12")
    entry = make_entry(
        plant_subentry(
            "Lily", sensors={"soil_moisture": probe.entities["moisture"]}, subentry_id="p1"
        ),
        options={"stale_hours": 12, "check_unassigned_sensors": False, "task_language": "pl"},
    )
    await setup(hass, entry)
    response = await hass.services.async_call(
        "soil_mate", "get_status", {}, blocking=True, return_response=True
    )
    (task,) = response["tasks"]  # type: ignore[index]
    assert task["summary"] == "Sprawdź ziemię palcem: Lily"
    assert task["plants"] == ["Lily"] and task["severity"] == "warning"
    assert task["since"].startswith("2026-11-30") and task["due"] == "2026-11-30"
    assert task["actions"] == [
        {
            "action": f"SOIL_MATE_DONE::{task['key']}",
            "title": "Zrobione: Sprawdź ziemię palcem: Lily",
        }
    ]
    assert task["snooze_action"] == {
        "action": f"SOIL_MATE_SNOOZE::{task['key']}",
        "title": "Jutro: Sprawdź ziemię palcem: Lily",
    }
    assert response["plants"][0]["tasks"][0]["key"] == task["key"]  # type: ignore[index]

    # "Tomorrow" hides the task until the next day.
    hass.bus.async_fire(
        "mobile_app_notification_action", {"action": task["snooze_action"]["action"]}
    )
    await hass.async_block_till_done()
    assert await todo_items(hass) == []
    freezer.tick(timedelta(days=1))
    hass.states.async_set(
        probe.entities["moisture"],
        "12",
        {"device_class": "moisture", "unit_of_measurement": "%"},
        force_update=True,
    )
    async_fire_time_changed(hass)
    await hass.async_block_till_done()
    assert len(await todo_items(hass)) == 1


async def test_blueprint_sends_tasks_to_the_right_phones(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
) -> None:
    """Runs the blueprint: arrival push to the arriving person, new tasks to everyone home."""
    freezer.move_to("2026-11-30 20:00:00+00:00")  # midday in the test time zone, not quiet hours
    probe = make_sensor("a1", moisture="12")
    entry = make_entry(
        plant_subentry(
            "Lily", sensors={"soil_moisture": probe.entities["moisture"]}, subentry_id="p1"
        )
    )
    await setup(hass, entry)
    phones = MockConfigEntry(domain="mobile_app")
    phones.add_to_hass(hass)
    devices: dict[str, str] = {}
    for person in ("anna", "bob"):
        device = dr.async_get(hass).async_get_or_create(
            config_entry_id=phones.entry_id,
            identifiers={("mobile_app", person)},
            name=f"{person} phone",
        )
        devices[person] = device.id
        tracker = er.async_get(hass).async_get_or_create(
            "device_tracker",
            "mobile_app",
            person,
            device_id=device.id,
            suggested_object_id=f"{person}_phone",
        )
        hass.states.async_set(tracker.entity_id, "home")
        hass.states.async_set(
            f"person.{person}", "not_home", {"device_trackers": [tracker.entity_id]}
        )
    hass.states.async_set("person.bob", "home", {"device_trackers": ["device_tracker.bob_phone"]})
    sent = {p: async_mock_service(hass, "notify", f"mobile_app_{p}_phone") for p in devices}

    folder = Path(hass.config.path("blueprints/automation/soil_mate"))
    await hass.async_add_executor_job(_install_blueprint, folder)
    assert await async_setup_component(
        hass,
        "automation",
        {
            "automation": [
                {
                    "id": "plants",
                    "use_blueprint": {
                        "path": "soil_mate/plant_care_notifications.yaml",
                        "input": {
                            "devices": list(devices.values()),
                            "people": ["person.anna", "person.bob"],
                            "snooze_button": True,
                            "new_tasks": False,
                        },
                    },
                }
            ]
        },
    )
    await hass.async_block_till_done()

    hass.states.async_set("person.anna", "home", {"device_trackers": ["device_tracker.anna_phone"]})
    await hass.async_block_till_done()
    assert len(sent["anna"]) == 1 and sent["bob"] == []
    push = sent["anna"][0].data
    assert push["message"] == "Check the soil with a finger: Lily"
    titles = [a["title"] for a in push["data"]["actions"]]
    assert titles == [
        "Done: Check the soil with a finger: Lily",
        "Tomorrow: Check the soil with a finger: Lily",
    ]

    # With "new tasks" off, an ordinary new task sends nothing...
    hass.bus.async_fire(
        "soil_mate_task_due", {"severity": "warning", "plants": ["Lily"], "task_type": "rotate"}
    )
    await hass.async_block_till_done()
    assert len(sent["anna"]) == 1 and sent["bob"] == []
    # ...but a new watering task while both are home goes to both phones.
    hass.bus.async_fire(
        "soil_mate_task_due", {"severity": "warning", "plants": ["Lily"], "task_type": "water"}
    )
    await hass.async_block_till_done()
    assert len(sent["anna"]) == 2 and len(sent["bob"]) == 1
    await hass.services.async_call(
        "automation", "turn_off", {"entity_id": "all"}, blocking=True
    )  # no time trigger outlives the test


def _install_blueprint(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    shutil.copy(BLUEPRINT, folder / BLUEPRINT.name)
