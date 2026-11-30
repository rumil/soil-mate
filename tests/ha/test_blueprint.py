"""The notification blueprint is valid and the buttons it creates are handled (brief section 10)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import yaml
from homeassistant.components.automation.config import (
    AUTOMATION_BLUEPRINT_SCHEMA,
    async_validate_config_item,
)
from homeassistant.components.blueprint.models import Blueprint, BlueprintInputs
from homeassistant.core import Context, HomeAssistant
from homeassistant.util.yaml.loader import load_yaml_dict
from pytest_homeassistant.common import MockConfigEntry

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
    assert {"devices", "todo_entity", "critical_script", "people"} <= set(blueprint.inputs)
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
    assert "SOIL_MATE_DONE::" in raw and "soil_mate_anomaly" in raw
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
