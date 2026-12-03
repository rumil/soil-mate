"""The blueprints are valid generic examples and run against Soil Mate (D-071, D-082)."""

from __future__ import annotations

import shutil
from collections.abc import AsyncIterator, Callable
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
import yaml
from freezegun.api import FrozenDateTimeFactory
from homeassistant.components.automation.config import (
    AUTOMATION_BLUEPRINT_SCHEMA,
    async_validate_config_item,
)
from homeassistant.components.blueprint.models import Blueprint, BlueprintInputs
from homeassistant.core import Context, HomeAssistant, ServiceCall
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from homeassistant.util.yaml.loader import load_yaml_dict
from pytest_homeassistant.common import (
    MockConfigEntry,
    async_fire_time_changed,
    async_mock_service,
)

from custom_components.soil_mate.core import events as ev

from .conftest import FakeSensor, plant_subentry
from .test_plants import entity, open_tasks, setup

FOLDER = Path(__file__).parents[2] / "blueprints/automation/soil_mate"
BLUEPRINTS = sorted(p.name for p in FOLDER.glob("*.yaml"))
REQUIRED: dict[str, dict[str, Any]] = {
    "new_task_notification.yaml": {"devices": ["dev1"]},
    "daily_task_list.yaml": {"devices": ["dev1"]},
    "anomaly_notification.yaml": {},
    "plant_actions.yaml": {},
}


def test_the_expected_blueprints_exist() -> None:
    assert sorted(REQUIRED) == BLUEPRINTS


@pytest.mark.parametrize("name", sorted(REQUIRED))
async def test_blueprint_is_valid(hass: HomeAssistant, name: str) -> None:
    path = FOLDER / name
    data = load_yaml_dict(str(path))
    blueprint = Blueprint(data, expected_domain="automation", schema=AUTOMATION_BLUEPRINT_SCHEMA)
    assert blueprint.validate() is None
    inputs = BlueprintInputs(
        blueprint, {"use_blueprint": {"path": f"soil_mate/{name}", "input": REQUIRED[name]}}
    )
    inputs.validate()
    config = inputs.async_substitute()
    config["id"] = "test"
    validated = await async_validate_config_item(hass, "test", config)
    assert validated is not None and validated.validation_error is None
    raw = path.read_text(encoding="utf-8")
    assert "uid" not in raw  # texts and buttons come ready from Soil Mate, no parsing of task keys
    assert f"blueprints/automation/soil_mate/{name}" in raw  # source_url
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
    (item,) = await open_tasks(hass)
    # A button the task does not have records nothing (no fertilizer joined this check).
    hass.bus.async_fire(
        "mobile_app_notification_action",
        {"action": f"SOIL_MATE_FED::{item['key']}"},
        context=Context(user_id="phone-user"),
    )
    await hass.async_block_till_done()
    manager = entry.runtime_data.manager
    assert ev.last(manager.events("p1"), ev.EventType.WATERING) is None
    assert len(await open_tasks(hass)) == 1
    # A soil check of a pot with a sensor takes "dry, watered" (D-098).
    hass.bus.async_fire(
        "mobile_app_notification_action",
        {"action": f"SOIL_MATE_DRY::{item['key']}"},
        context=Context(user_id="phone-user"),
    )
    await hass.async_block_till_done()
    watering = ev.last(manager.events("p1"), ev.EventType.WATERING)
    assert watering is not None and watering.user_id == "phone-user"
    assert [(c.answer.value, c.moisture) for c in manager.checks("p1")] == [("dry", 12.0)]
    assert await open_tasks(hass) == []
    # Unknown or stale actions are ignored.
    hass.bus.async_fire("mobile_app_notification_action", {"action": "SOIL_MATE_DONE::gone"})
    hass.bus.async_fire("mobile_app_notification_action", {"action": "OTHER"})
    await hass.async_block_till_done()
    assert ev.last(entry.runtime_data.manager.events("p2"), ev.EventType.WATERING) is None


async def test_still_moist_holds_the_task_until_the_soil_dried_further(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
) -> None:
    """D-098: "still moist" records no watering and asks again a day later, 3 pp drier."""
    probe = make_sensor("a1", moisture="17")
    entry = make_entry(
        plant_subentry(
            "Lily", sensors={"soil_moisture": probe.entities["moisture"]}, subentry_id="p1"
        )
    )
    await setup(hass, entry)
    (item,) = await open_tasks(hass)
    await hass.services.async_call(
        "soil_mate",
        "press_task_button",
        {"task_key": item["key"], "button": 2},
        blocking=True,
        context=Context(user_id="carer"),
    )
    await hass.async_block_till_done()
    manager = entry.runtime_data.manager
    assert ev.last(manager.events("p1"), ev.EventType.WATERING) is None
    assert [(c.answer.value, c.moisture) for c in manager.checks("p1")] == [("moist", 17.0)]
    assert await open_tasks(hass) == []

    async def later(hours: float, moisture: str) -> list[dict[str, Any]]:
        freezer.tick(timedelta(hours=hours))
        state = hass.states.get(probe.entities["moisture"])
        assert state is not None
        hass.states.async_set(state.entity_id, moisture, state.attributes)
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
        return await open_tasks(hass)

    assert await later(25, "16") == []  # a day later, but only 1 pp drier
    (back,) = await later(1, "14")
    assert back["type"] == "check_soil" and back["key"] != item["key"]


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
        options={"task_language": "pl"},
    )
    await setup(hass, entry)
    response = await hass.services.async_call(
        "soil_mate", "get_status", {}, blocking=True, return_response=True
    )
    (task,) = response["tasks"]  # type: ignore[index]
    assert task["summary"] == "Sprawdź ziemię palcem: Lily"
    assert task["plants"] == ["Lily"] and task["severity"] == "warning"
    assert task["device_ids"] == entry.runtime_data.manager.device_ids(["p1"]) != []
    assert task["since"].startswith("2026-11-30") and task["due"] == "2026-11-30"
    # Named by their effect (D-078); a soil check takes its answers (D-098).
    assert task["actions"] == [
        {"action": f"SOIL_MATE_DRY::{task['key']}", "title": "Sucha, podlana: Lily"},
        {"action": f"SOIL_MATE_MOIST::{task['key']}", "title": "Wilgotna, nie podlewam: Lily"},
    ]
    assert task["action"] == "Sprawdź ziemię palcem" and task["target"] == "Lily"
    assert task["why"] == "Ziemia 12%, doniczka jeszcze się uczy"
    assert "snooze_action" not in task
    assert response["plants"][0]["tasks"][0]["key"] == task["key"]  # type: ignore[index]


async def _phone(hass: HomeAssistant, name: str) -> tuple[str, list[ServiceCall]]:
    phones = MockConfigEntry(domain="mobile_app")
    phones.add_to_hass(hass)
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=phones.entry_id, identifiers={("mobile_app", name)}, name=f"{name} phone"
    )
    return device.id, async_mock_service(hass, "notify", f"mobile_app_{name}_phone")


@pytest.fixture
async def automations(hass: HomeAssistant) -> AsyncIterator[Callable[..., Any]]:
    """Set up automations from the blueprints, from the test's own copy of the folder."""
    folder = Path(hass.config.path("blueprints/automation/soil_mate"))
    await hass.async_add_executor_job(_install_blueprints, folder)

    async def _setup(*items: tuple[str, dict[str, Any]]) -> None:
        config = [
            {"id": f"a{i}", "use_blueprint": {"path": f"soil_mate/{name}", "input": inputs}}
            for i, (name, inputs) in enumerate(items)
        ]
        assert await async_setup_component(hass, "automation", {"automation": config})
        await hass.async_block_till_done()

    yield _setup
    await hass.services.async_call("automation", "turn_off", {"entity_id": "all"}, blocking=True)
    await hass.async_add_executor_job(shutil.rmtree, folder.parents[1])


def _install_blueprints(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    for name in BLUEPRINTS:
        shutil.copy(FOLDER / name, folder / name)


async def _lily(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    moisture: str = "12",
) -> MockConfigEntry:
    probe = make_sensor("a1", moisture=moisture)
    entry = make_entry(
        plant_subentry(
            "Lily", sensors={"soil_moisture": probe.entities["moisture"]}, subentry_id="p1"
        )
    )
    await setup(hass, entry)
    return entry


async def test_new_task_blueprint_pushes_the_task_with_its_buttons(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
    automations: Callable[..., Any],
) -> None:
    freezer.move_to("2026-11-30 20:00:00+00:00")
    await _lily(hass, make_sensor, make_entry)
    anna, sent = await _phone(hass, "anna")
    bob, urgent_only = await _phone(hass, "bob")
    carl, lily_only = await _phone(hass, "carl")
    dave, other_only = await _phone(hass, "dave")
    (task,) = await open_tasks(hass)
    (lily,) = task["device_ids"]
    await automations(
        ("new_task_notification.yaml", {"devices": [anna]}),
        ("new_task_notification.yaml", {"devices": [bob], "only_urgent": True}),
        ("new_task_notification.yaml", {"devices": [carl], "plants": [lily]}),
        ("new_task_notification.yaml", {"devices": [dave], "plants": [anna]}),  # not a plant
    )
    due = {"task_key": task["key"], "device_ids": [lily], "plants": ["Lily"], "severity": "warning"}
    hass.bus.async_fire("soil_mate_task_due", due | {"task_type": "check_soil"})
    await hass.async_block_till_done()
    (push,) = sent
    assert push.data["title"] == "Check the soil with a finger: Lily"
    assert push.data["message"] == task["why"]
    assert [a["title"] for a in push.data["data"]["actions"]] == [
        "Dry, watered: Lily",
        "Still moist, not watering: Lily",
    ]
    assert urgent_only == [] and len(lily_only) == 1 and other_only == []
    # A task that is already gone sends nothing.
    hass.bus.async_fire("soil_mate_task_due", due | {"task_key": "gone", "task_type": "water"})
    await hass.async_block_till_done()
    assert len(sent) == 1 and urgent_only == []


async def test_daily_blueprint_lists_todays_tasks(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
    automations: Callable[..., Any],
) -> None:
    freezer.move_to("2026-11-30 20:00:00+00:00")
    await _lily(hass, make_sensor, make_entry)
    anna, sent = await _phone(hass, "anna")
    hass.states.async_set("person.anna", "not_home")
    await automations(
        ("daily_task_list.yaml", {"devices": [anna]}),
        ("daily_task_list.yaml", {"devices": [anna], "people": ["person.anna"]}),
    )
    await hass.services.async_call(
        "automation", "trigger", {"entity_id": "all", "skip_condition": False}, blocking=True
    )
    await hass.async_block_till_done()
    (push,) = sent  # the second one waits for someone at home
    assert push.data["title"] == "Plants"
    assert push.data["message"] == "Check the soil with a finger: Lily"
    assert [a["title"] for a in push.data["data"]["actions"]] == [
        "Dry, watered: Lily",
        "Still moist, not watering: Lily",
    ]


async def test_anomaly_blueprint_uses_the_phone_or_a_script(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    automations: Callable[..., Any],
) -> None:
    entry = await _lily(hass, make_sensor, make_entry, moisture="40")
    anna, sent = await _phone(hass, "anna")
    scripted = async_mock_service(hass, "script", "alert")
    (lily,) = entry.runtime_data.manager.device_ids(["p1"])
    await automations(
        ("anomaly_notification.yaml", {"devices": [anna], "kinds": ["wet_too_long"]}),
        ("anomaly_notification.yaml", {"script": "script.alert", "plants": [lily]}),
        ("anomaly_notification.yaml", {"script": "script.alert", "plants": [anna]}),
    )
    anomaly = {
        "plant_id": "p1",
        "device_id": lily,
        "plant": "Lily",
        "anomaly": "wet_too_long",
        "severity": "warning",
        "title": "Too wet: Lily",
        "message": "Wet for 10 days",
    }
    hass.bus.async_fire("soil_mate_anomaly", anomaly)
    hass.bus.async_fire("soil_mate_anomaly", anomaly | {"anomaly": "weak_watering"})
    await hass.async_block_till_done()
    (push,) = sent
    assert push.data["title"] == "Too wet: Lily" and push.data["message"] == "Wet for 10 days"
    assert [c.data["notification_id"] for c in scripted] == [
        "soil_mate_wet_too_long_p1",
        "soil_mate_weak_watering_p1",
    ]


async def test_anomaly_blueprint_routes_critical_ones_to_the_script_with_the_phones(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    automations: Callable[..., Any],
    freezer: FrozenDateTimeFactory,
) -> None:
    """As the 0.7 blueprint did: critical anomalies through the user's alert script with the
    phones as `targets`, warnings as a push, and quiet hours that hold back only warnings."""
    entry = await _lily(hass, make_sensor, make_entry, moisture="40")
    anna, sent = await _phone(hass, "anna")
    notify = (
        er.async_get(hass)
        .async_get_or_create("notify", "mobile_app", "anna", device_id=anna)
        .entity_id
    )
    scripted = async_mock_service(hass, "script", "alert")
    (lily,) = entry.runtime_data.manager.device_ids(["p1"])
    await automations(
        (
            "anomaly_notification.yaml",
            {
                "devices": [anna],
                "script": "script.alert",
                "script_for": "critical",
                "quiet_start": "22:00:00",
                "quiet_end": "08:00:00",
            },
        )
    )
    warning = {
        "plant_id": "p1",
        "device_id": lily,
        "plant": "Lily",
        "anomaly": "wet_too_long",
        "severity": "warning",
        "title": "Too wet: Lily",
        "message": "Wet for 10 days",
    }
    critical = warning | {"severity": "critical", "message": "Wet for 20 days"}

    freezer.move_to(dt_util.now().replace(hour=12, minute=0))
    hass.bus.async_fire("soil_mate_anomaly", warning)
    hass.bus.async_fire("soil_mate_anomaly", critical)
    await hass.async_block_till_done()
    assert [c.data["message"] for c in sent] == ["Wet for 10 days"]
    (call,) = scripted
    assert call.data["targets"] == [notify] and call.data["severity"] == "critical"
    assert call.data["plant"] == "Lily" and call.data["device_id"] == lily

    # At night only the critical one goes out.
    freezer.move_to(dt_util.now().replace(hour=23, minute=0))
    hass.bus.async_fire("soil_mate_anomaly", warning)
    hass.bus.async_fire("soil_mate_anomaly", critical)
    await hass.async_block_till_done()
    assert len(sent) == 1 and len(scripted) == 2


async def test_plant_actions_blueprint_runs_the_users_actions(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    automations: Callable[..., Any],
) -> None:
    entry = await _lily(hass, make_sensor, make_entry, moisture="40")
    attention = entity(hass, entry, "p1", "binary_sensor:needs_attention")
    assert hass.states.get(attention).state == "off"
    calls = {name: async_mock_service(hass, "test", name) for name in ("on", "off", "care")}
    await automations(
        (
            "plant_actions.yaml",
            {
                "attention": [attention],
                "attention_on": [{"action": "test.on"}],
                "attention_off": [{"action": "test.off"}],
                "care_recorded": [
                    {"action": "test.care", "data": {"plant": "{{ trigger.event.data.plant_id }}"}}
                ],
            },
        )
    )
    hass.states.async_set(attention, "on")
    await hass.async_block_till_done()
    hass.states.async_set(attention, "off")
    await hass.async_block_till_done()
    button = entity(hass, entry, "p1", "button:mark_watered")
    await hass.services.async_call("button", "press", target={"entity_id": button}, blocking=True)
    await hass.async_block_till_done()
    assert (len(calls["on"]), len(calls["off"])) == (1, 1)
    assert [c.data["plant"] for c in calls["care"]] == ["p1"]
