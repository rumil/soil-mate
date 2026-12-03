"""Open tasks in the Needs attention attributes and the press_task_button action (D-096)."""

from __future__ import annotations

from collections.abc import Callable

import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import Context, HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from pytest_homeassistant.common import MockConfigEntry, MockUser

from custom_components.soil_mate.const import DOMAIN
from custom_components.soil_mate.core.events import EventType

from .conftest import FakeSensor
from .test_fertilizer import _thirsty_plant
from .test_plants import entity


async def test_needs_attention_lists_tasks_and_buttons(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
) -> None:
    entry = await _thirsty_plant(hass, make_sensor, make_entry, freezer)
    state = hass.states.get(entity(hass, entry, "p1", "binary_sensor:needs_attention"))
    assert state is not None and state.state == "on"
    attrs = state.attributes
    assert attrs["task_count"] == 1
    assert attrs["task_1_action"] == "Podlej z nawozem"
    assert attrs["task_1_button_1"] == "Podlane z nawozem"
    assert attrs["task_1_button_2"] == "Podlane bez nawozu"
    assert attrs["task_1_button_3"] == "Wilgotna, nie podlewam"
    assert attrs["task_2_action"] is None and attrs["task_2_button_1"] is None
    (task,) = attrs["tasks"]
    assert task["type"] == "water"
    assert [b["action"] for b in task["buttons"]] == ["fed", "done", "moist"]


async def test_press_task_button_records_the_user(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
    hass_read_only_user: MockUser,
) -> None:
    entry = await _thirsty_plant(hass, make_sensor, make_entry, freezer)
    plant = entity(hass, entry, "p1", "binary_sensor:needs_attention")

    # A dashboard drawn before the task changed: the expected kind no longer matches.
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(
            DOMAIN,
            "press_task_button",
            {"plant": plant, "task": 1, "button": 1, "task_type": "fertilize"},
            blocking=True,
        )
    assert err.value.translation_key == "task_changed"
    with pytest.raises(ServiceValidationError) as err:
        await hass.services.async_call(
            DOMAIN, "press_task_button", {"plant": plant, "task": 2}, blocking=True
        )
    assert err.value.translation_key == "no_task"

    # A user without admin rights presses "Watered with fertilizer" from a dashboard.
    response = await hass.services.async_call(
        DOMAIN,
        "press_task_button",
        {"plant": plant, "task": 1, "button": 1, "task_type": "water"},
        blocking=True,
        return_response=True,
        context=Context(user_id=hass_read_only_user.id),
    )
    assert response == {
        "task": "Podlej z nawozem",
        "plant": "Monstera",
        "button": "Podlane z nawozem",
    }
    await hass.async_block_till_done()
    events = entry.runtime_data.manager.events("p1")[-2:]
    assert {e.event_type for e in events} == {EventType.WATERING, EventType.FERTILIZING}
    assert {e.user_id for e in events} == {hass_read_only_user.id}
    state = hass.states.get(plant)
    assert state.state == "off" and state.attributes["task_count"] == 0


async def test_press_task_button_by_key(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
) -> None:
    entry = await _thirsty_plant(hass, make_sensor, make_entry, freezer)
    key = entry.runtime_data.manager.visible_tasks()[0].key
    await hass.services.async_call(
        DOMAIN, "press_task_button", {"task_key": key, "button": 2}, blocking=True
    )
    await hass.async_block_till_done()
    # The second button: watered without fertilizer.
    assert entry.runtime_data.manager.events("p1")[-1].event_type is EventType.WATERING
