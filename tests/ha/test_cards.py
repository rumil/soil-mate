"""Soil Mate's cards: their data and buttons over the websocket, and the script (D-078)."""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr
from homeassistant.setup import async_setup_component
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed
from pytest_homeassistant.typing import ClientSessionGenerator, WebSocketGenerator

from custom_components.soil_mate.cards import _upcoming
from custom_components.soil_mate.core.tasks import Severity, TaskCandidate, TaskType
from custom_components.soil_mate.texts import period_text, plural_form

from .conftest import FakeSensor, plant_subentry
from .test_plants import entity, setup

MOISTURE = {"device_class": "moisture", "unit_of_measurement": "%"}
CARDS = Path(__file__).parents[2] / "cards"
# The sample data of the cards' own tests must look like what the integration sends.
SAMPLE = json.loads((CARDS / "test" / "data.json").read_text(encoding="utf-8"))


async def _dry_plant(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
) -> MockConfigEntry:
    """A keep-moist plant below its safety floor for over an hour: "water now"."""
    freezer.move_to("2026-11-30 10:00:00+00:00")
    probe = make_sensor("a1", area_name="Room A", moisture="12")
    entry = make_entry(
        plant_subentry(
            "Monstera", sensors={"soil_moisture": probe.entities["moisture"]}, subentry_id="p1"
        ),
        options={"task_language": "pl"},
    )
    await setup(hass, entry)
    for _ in range(3):
        freezer.tick(timedelta(minutes=35))
        hass.states.async_set(probe.entities["moisture"], "12", MOISTURE, force_update=True)
        async_fire_time_changed(hass)
        await hass.async_block_till_done()
    return entry


async def _subscribe(client: Any, language: str = "en") -> dict[str, Any]:
    await client.send_json_auto_id({"type": "soil_mate/cards/subscribe", "language": language})
    result = await client.receive_json()
    assert result["success"], result
    event = await client.receive_json()
    return event["event"]  # type: ignore[no-any-return]


async def test_cards_get_plants_tasks_and_texts(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
    hass_ws_client: WebSocketGenerator,
) -> None:
    client = await hass_ws_client(hass)  # authenticated before the clock moves
    entry = await _dry_plant(hass, make_sensor, make_entry, freezer)
    data = await _subscribe(client, "en")

    device = dr.async_get(hass).async_get_device_by_identifier(("soil_mate", "p1"), entry.entry_id)
    assert device is not None
    (plant,) = data["plants"]
    assert plant["name"] == "Monstera" and plant["device_id"] == device.id
    assert plant["status"] == "water_now" and plant["level"] == "critical"
    assert plant["status_label"] == "Water now"  # the viewer's language
    assert plant["moisture"] == 12 and plant["has_sensor"] is True
    assert plant["status_entity"] == entity(hass, entry, "p1", "sensor:status")

    (task,) = data["tasks"]
    # Task texts follow the task language (shared by the household), D-078.
    assert task["action"] == "Podlej" and task["target"] == "Monstera"
    assert task["why"] == "Ziemia 12%, poniżej minimum"
    assert task["description"].startswith("Wilgotność ziemi 12%")
    assert task["description"].endswith("Soil Mate zapyta znowu, gdy ziemia bardziej przeschnie.")
    assert task["buttons"] == [
        {"action": "done", "label": "Podlane", "primary": True},
        {"action": "moist", "label": "Wilgotna, nie podlewam", "primary": False},
    ]
    assert task["device_ids"] == [device.id] and task["level"] == "critical"
    assert data["texts"]["tasks_title"] == "To do"
    assert data["task_language"] == "pl"
    assert set(data) == set(SAMPLE)
    assert set(plant) == set(SAMPLE["plants"][0])
    assert set(task) == set(SAMPLE["tasks"][0])
    assert set(SAMPLE["texts"]) <= set(data["texts"])


async def test_card_button_records_the_care_and_updates_the_cards(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
    hass_ws_client: WebSocketGenerator,
) -> None:
    client = await hass_ws_client(hass)  # authenticated before the clock moves
    entry = await _dry_plant(hass, make_sensor, make_entry, freezer)
    data = await _subscribe(client, "pl")
    key = data["tasks"][0]["key"]

    await client.send_json_auto_id({"type": "soil_mate/cards/action", "key": key, "action": "done"})
    message = await client.receive_json()
    while message.get("type") == "event":  # an update may arrive before the result
        message = await client.receive_json()
    assert message["success"] and message["result"] == {"done": True}
    await hass.async_block_till_done()
    last = hass.states.get(entity(hass, entry, "p1", "sensor:last_watered"))
    assert last.attributes["source"] == "card"

    # The same button again: the task is gone, nothing is recorded twice.
    await client.send_json_auto_id({"type": "soil_mate/cards/action", "key": key, "action": "done"})
    message = await client.receive_json()
    while message.get("type") == "event":
        assert message["event"]["tasks"] == []
        message = await client.receive_json()
    assert message["result"] == {"done": False}


async def test_cards_without_soil_mate(
    hass: HomeAssistant, hass_ws_client: WebSocketGenerator
) -> None:
    assert await async_setup_component(hass, "soil_mate", {})
    client = await hass_ws_client(hass)
    data = await _subscribe(client, "pl")
    assert data["error"] == "not_set_up" and data["texts"]["not_set_up"]
    await client.send_json_auto_id({"type": "soil_mate/cards/action", "key": "x", "action": "done"})
    message = await client.receive_json()
    assert not message["success"] and message["error"]["code"] == "not_set_up"


async def test_cards_script_is_served_and_added_to_the_frontend(
    hass: HomeAssistant,
    make_entry: Callable[..., MockConfigEntry],
    hass_client: ClientSessionGenerator,
) -> None:
    hass.config.components.add("frontend")
    with patch("homeassistant.components.frontend.add_extra_js_url") as add:
        await setup(hass, make_entry())
    (url,) = add.call_args.args[1:]
    assert url.startswith("/soil_mate/cards/soil-mate-cards.js?v=")
    client = await hass_client()
    resp = await client.get("/soil_mate/cards/soil-mate-cards.js")
    assert resp.status == 200


def test_periods_and_plurals() -> None:
    labels = {
        f"component.soil_mate.selector.time_unit.options.{k}": v
        for k, v in {
            "day_many": "dni",
            "week_one": "tydzień",
            "week_few": "tygodnie",
            "month_few": "miesiące",
            "month_many": "miesięcy",
        }.items()
    }
    assert period_text(labels, 7, "pl") == "tydzień"
    assert period_text(labels, 28, "pl") == "4 tygodnie"
    assert period_text(labels, 30, "pl") == "30 dni"
    assert period_text(labels, 730, "pl") == "24 miesiące"
    assert period_text(labels, 365, "pl") == "12 miesięcy"
    assert [plural_form(n, "pl") for n in (1, 2, 5, 12, 22, 25)] == [
        "one",
        "few",
        "many",
        "many",
        "few",
        "many",
    ]
    assert plural_form(2, "en") == "many"


def test_every_text_the_cards_use_is_translated() -> None:
    strings = json.loads(
        (Path(__file__).parents[2] / "custom_components/soil_mate/strings.json").read_text()
    )
    known = set(strings["selector"]["card_text"]["options"])
    used: set[str] = set()
    for source in (CARDS / "src").glob("*.ts"):
        code = source.read_text(encoding="utf-8")
        used |= set(re.findall(r'text\(\w+, "(\w+)"', code))
        used |= set(re.findall(r'this\.message\("(\w+)"\)', code))
        used |= {f"editor_{n}" for n in re.findall(r'\{ name: "(\w+)"', code)}
        used |= set(re.findall(r"texts\.(\w+)", code))
    used |= {f"threshold_{k}" for k in ("learned", "manual", "fallback")}
    used |= {"tasks_one", "tasks_few", "tasks_many"}
    assert used <= known, used - known


def test_a_watering_expected_later_today_is_upcoming_until_it_is_a_task() -> None:
    """Review: a forecast due later today was neither a task nor on the upcoming card."""
    today = date(2026, 11, 30)
    snap = SimpleNamespace(
        plant=SimpleNamespace(archived=False),
        result=SimpleNamespace(
            forecast=SimpleNamespace(due=datetime(2026, 11, 30, 18, tzinfo=UTC))
        ),
        pot=SimpleNamespace(forecast_target=None),
        scheduled=(),
    )
    tasks: list[TaskCandidate] = []
    manager = SimpleNamespace(
        coordinators={"p1": SimpleNamespace(data=snap)},
        plants=lambda: {"p1": SimpleNamespace(name="Monstera", custom_name=None)},
        visible_tasks=lambda day=None: tasks,
    )
    labels: dict[str, str] = {}
    (item,) = _upcoming(manager, labels, {}, today)  # type: ignore[arg-type]
    assert item["date"] == "2026-11-30" and item["type"] == "water"
    tasks.append(TaskCandidate("plant:p1:water:x", "p1", TaskType.WATER, today, Severity.CRITICAL))
    assert _upcoming(manager, labels, {}, today) == []  # type: ignore[arg-type]
