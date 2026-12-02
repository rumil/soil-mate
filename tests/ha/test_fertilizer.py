"""Fertilizer in Home Assistant: the level entity, liquid fertilizer joining the watering and the
"watered with fertilizer" button (D-093)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta
from unittest.mock import patch

from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed

from custom_components.soil_mate.const import DOMAIN
from custom_components.soil_mate.coordinator import PlantCoordinator
from custom_components.soil_mate.core.events import EventSource, EventType
from custom_components.soil_mate.core.pot import PotModel

from .conftest import FakeSensor, plant_subentry
from .test_plants import entity, setup

MOISTURE = {"device_class": "moisture", "unit_of_measurement": "%"}


async def _thirsty_plant(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
    *,
    mode: str = "liquid",
) -> MockConfigEntry:
    """In season, a calibrated pot below its threshold, above the safety floor: "water"."""
    freezer.move_to("2026-06-10 10:00:00+00:00")
    probe = make_sensor("a1", moisture="22")
    entry = make_entry(
        plant_subentry(
            "Monstera",
            sensors={"soil_moisture": probe.entities["moisture"]},
            subentry_id="p1",
            extra={"fertilizing_mode": mode, "fertilizing_days": 30},
        ),
        options={"task_language": "pl"},
    )
    # The pot as learned from its history (not simulated here): threshold 30 %.
    with patch.object(PlantCoordinator, "_async_learn", autospec=True) as learn:

        async def calibrated(coordinator: PlantCoordinator, *_: object) -> None:
            coordinator.pot = PotModel(cycles_since_reset=3, threshold=30.0)

        learn.side_effect = calibrated
        await setup(hass, entry)
        manager = entry.runtime_data.manager
        # Fertilized 26 days ago: due in 4 days, within the week it may join the watering.
        manager.async_record_event(
            "p1",
            EventType.FERTILIZING,
            source=EventSource.SERVICE,
            at=dt_util.utcnow() - timedelta(days=26),
        )
        for _ in range(3):
            freezer.tick(timedelta(minutes=35))
            hass.states.async_set(probe.entities["moisture"], "22", MOISTURE, force_update=True)
            async_fire_time_changed(hass)
            await hass.async_block_till_done()
    return entry


async def test_liquid_fertilizer_joins_the_watering(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
) -> None:
    entry = await _thirsty_plant(hass, make_sensor, make_entry, freezer)
    manager = entry.runtime_data.manager
    tasks = manager.visible_tasks()
    assert [t.task_type.value for t in tasks] == ["water"]
    water = tasks[0]
    assert "with_fertilizer" in water.reasons

    level = hass.states.get(entity(hass, entry, "p1", "sensor:fertilizer_level"))
    assert level is not None and level.state == "low"
    assert level.attributes["days_left"] == 4 and level.attributes["resting"] is False

    assert manager.async_task_action(water.key, "fed", None, EventSource.CARD)
    await hass.async_block_till_done()
    events = manager.events("p1")
    # Both at the same moment; their order is not defined.
    assert {e.event_type for e in events[-2:]} == {EventType.WATERING, EventType.FERTILIZING}
    level = hass.states.get(entity(hass, entry, "p1", "sensor:fertilizer_level"))
    assert level.state == "ok"
    assert not [t for t in manager.visible_tasks() if t.task_type.value == "fertilize"]


async def test_watered_without_fertilizer_keeps_it_for_later(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
) -> None:
    entry = await _thirsty_plant(hass, make_sensor, make_entry, freezer)
    manager = entry.runtime_data.manager
    water = manager.visible_tasks()[0]
    assert manager.async_task_action(water.key, "done", None, EventSource.CARD)
    await hass.async_block_till_done()
    assert manager.events("p1")[-1].event_type is EventType.WATERING
    # Not yet due and no water task: nothing now, its own task comes on its date.
    assert not [t for t in manager.visible_tasks() if t.task_type.value == "fertilize"]


async def test_sticks_have_their_own_task_and_no_level_when_off(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
) -> None:
    entry = await _thirsty_plant(hass, make_sensor, make_entry, freezer, mode="long_acting")
    tasks = entry.runtime_data.manager.visible_tasks()
    assert [t.task_type.value for t in tasks] == ["water"]
    assert "with_fertilizer" not in tasks[0].reasons
    level = hass.states.get(entity(hass, entry, "p1", "sensor:fertilizer_level"))
    assert level is not None and level.state == "low"


async def test_no_fertilizer_entity_when_fertilizing_is_off(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
    freezer: FrozenDateTimeFactory,
) -> None:
    entry = await _thirsty_plant(hass, make_sensor, make_entry, freezer, mode="off")
    registry = er.async_get(hass)
    assert registry.async_get_entity_id("sensor", DOMAIN, "p1_fertilizer_level") is None
    assert not any(
        "with_fertilizer" in t.reasons for t in entry.runtime_data.manager.visible_tasks()
    )
