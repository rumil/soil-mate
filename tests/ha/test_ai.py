"""AI Task features (brief 9.2, 9.3), with the AI Task call patched."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest
from homeassistant.components.ai_task import GenDataTaskResult
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import device_registry as dr
from pytest_homeassistant.common import MockConfigEntry

from custom_components.soil_mate.ai import check_generated
from custom_components.soil_mate.const import DOMAIN

from .conftest import FakeSensor, plant_subentry
from .test_plants import setup

AI = {"stale_hours": 12, "check_unassigned_sensors": True, "ai_task_entity": "ai_task.helper"}
TARGET = "homeassistant.components.ai_task.async_generate_data"


def _result(data: Any) -> GenDataTaskResult:
    return GenDataTaskResult(conversation_id="c1", data=data)


async def test_summary_uses_only_computed_data(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
) -> None:
    probe = make_sensor("a1", moisture="12")
    entry = make_entry(
        plant_subentry(
            "Lily", sensors={"soil_moisture": probe.entities["moisture"]}, subentry_id="p1"
        ),
        options=AI,
    )
    await setup(hass, entry)
    with patch(TARGET, AsyncMock(return_value=_result("Lily needs a soil check."))) as gen:
        response = await hass.services.async_call(
            DOMAIN, "generate_summary", {}, blocking=True, return_response=True
        )
    assert response["text"] == "Lily needs a soil check."  # type: ignore[index]
    kwargs = gen.call_args.kwargs
    assert kwargs["entity_id"] == "ai_task.helper"
    assert '"plants_needing_action": ["Lily"]' in kwargs["instructions"]
    assert "Use ONLY the data given" in kwargs["instructions"]
    summary = hass.states.get("sensor.soil_mate_summary")
    assert summary.state not in ("unknown", "unavailable")
    assert summary.attributes["text"] == "Lily needs a soil check."


async def test_no_ai_entity_is_a_clear_error(
    hass: HomeAssistant, make_entry: Callable[..., MockConfigEntry]
) -> None:
    entry = make_entry(plant_subentry("Lily", subentry_id="p1"))
    await setup(hass, entry)
    with pytest.raises(ServiceValidationError):
        await hass.services.async_call(
            DOMAIN, "generate_summary", {}, blocking=True, return_response=True
        )


def test_generated_values_are_checked() -> None:
    raw = {
        "watering_style": "top_dry",
        "air_humidity_min": 120,  # outside the rules
        "temperature_min": 2,  # contradicts OpenPlantbook (15)
        "temperature_max": 30,
        "dormancy_months": ["11", "12"],
        "rationale": "x",
    }
    values, flagged = check_generated(raw, {"min_temp": 15, "max_temp": 32})
    assert values["watering_style"] == "top_dry" and values["dormancy_months"] == [11, 12]
    assert flagged == ["air_humidity_min", "temperature_min"]
    _, gap = check_generated({"temperature_min": 20, "temperature_max": 22}, None)
    assert gap == ["temperature_max"]


async def test_generated_profile_waits_for_acceptance(
    hass: HomeAssistant, make_entry: Callable[..., MockConfigEntry]
) -> None:
    entry = make_entry(
        plant_subentry(
            "Elephant ear", species_id=None, scientific_name="Alocasia amazonica", subentry_id="p1"
        ),
        options=AI,
    )
    await setup(hass, entry)
    manager = entry.runtime_data.manager
    manager.knowledge.async_put(
        "alocasia amazonica", {"openplantbook": {"min_temp": 16, "max_temp": 32}}
    )
    device = dr.async_get(hass).async_get_device_by_identifier((DOMAIN, "p1"), entry.entry_id)
    generated = {
        "watering_style": "keep_moist",
        "overwatering_sensitivity": "high",
        "air_humidity_min": 60,
        "temperature_min": 18,
        "temperature_max": 29,
        "dormancy_months": [],
        "dormancy_reduce_watering": False,
        "dormancy_no_fertilizing": True,
        "fertilizing_months": [4, 5, 6, 7, 8],
        "fertilizing_interval_days": 21,
        "repot_interval_months": 24,
        "toxic_to_pets": True,
        "base_drying_days": 6,
        "rationale": "Tropical aroid.",
    }
    with patch(TARGET, AsyncMock(return_value=_result(generated))):
        response = await hass.services.async_call(
            DOMAIN,
            "generate_profile",
            {"plant": device.id},
            blocking=True,
            return_response=True,  # type: ignore[union-attr]
        )
    assert response["flagged"] == [] and response["accepted"] is False  # type: ignore[index]
    before = manager.profile(manager.plant("p1"))
    assert before["watering_style"] == "top_dry"  # cautious default until accepted
    hass.config_entries.async_update_subentry(
        entry,
        entry.subentries["p1"],
        data=entry.subentries["p1"].data | {"external_accepted": True},
    )
    await hass.async_block_till_done()
    after = entry.runtime_data.manager.profile(entry.runtime_data.manager.plant("p1"))
    assert after["watering_style"] == "keep_moist" and after.origin("watering_style").value == "ai"
    assert after["temperature_min"] == 16  # OpenPlantbook's value wins for temperatures
