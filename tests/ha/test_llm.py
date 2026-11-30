"""Assist tools (brief 9.1): status, tasks, recording care with the user's id."""

from __future__ import annotations

from collections.abc import Callable

from homeassistant.core import Context, HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers import llm
from pytest_homeassistant.common import MockConfigEntry

from custom_components.soil_mate.core import events as ev

from .conftest import FakeSensor, plant_subentry
from .test_plants import entity, setup

OPTIONS = {"stale_hours": 12, "check_unassigned_sensors": True}


async def api(
    hass: HomeAssistant, language: str = "en", user_id: str | None = "u1"
) -> llm.APIInstance:
    return await llm.async_get_api(
        hass,
        "soil_mate",
        llm.LLMContext(
            platform="test",
            context=Context(user_id=user_id),
            language=language,
            assistant="conversation",
            device_id=None,
        ),
    )


async def call(instance: llm.APIInstance, name: str, **args: object) -> llm.ToolResult:
    return await instance.async_call_tool(llm.ToolInput(tool_name=name, tool_args=dict(args)))


async def test_assist_tools(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
) -> None:
    dry = make_sensor("a1", moisture="12")
    wet = make_sensor("b2", moisture="45")
    entry = make_entry(
        plant_subentry(
            "Lily", sensors={"soil_moisture": dry.entities["moisture"]}, subentry_id="p1"
        ),
        plant_subentry(
            "Fig",
            species_id="ficus_lyrata",
            scientific_name="Ficus lyrata",
            sensors={"soil_moisture": wet.entities["moisture"]},
            subentry_id="p2",
        ),
        options=OPTIONS,
    )
    await setup(hass, entry)
    instance = await api(hass)
    assert {t.name for t in instance.tools} == {
        "soil_mate_plant_status",
        "soil_mate_plant_tasks",
        "soil_mate_record_care",
    }
    assert all(t.integration == "soil_mate" for t in instance.tools)
    assert "only plants and actions" in instance.api_prompt

    status = await call(instance, "soil_mate_plant_status")
    assert not status.error
    assert status.data["plants_needing_action"] == ["Lily"]
    lily = next(p for p in status.data["plants"] if p["name"] == "Lily")
    assert lily["actions"] == ["Check the soil with a finger"]

    # Polish, and a plant found by its species name in Polish.
    pl = await api(hass, language="pl")
    one = await call(pl, "soil_mate_plant_status", plant="figowiec lirolistny")
    assert [p["name"] for p in one.data["plants"]] == ["Fig"]
    assert one.data["plants"][0]["status"] == "OK"
    lily_pl = await call(pl, "soil_mate_plant_status", plant="Lily")
    assert lily_pl.data["plants"][0]["actions"] == ["Sprawdź ziemię palcem"]

    # An alias set in HA works too.
    status_entity = entity(hass, entry, "p2", "sensor:status")
    er.async_get(hass).async_update_entity(status_entity, aliases={"fikus w salonie"})
    alias = await call(instance, "soil_mate_plant_status", plant="Fikus w salonie")
    assert [p["name"] for p in alias.data["plants"]] == ["Fig"]

    missing = await call(instance, "soil_mate_plant_status", plant="cactus")
    assert missing.error and set(missing.data["plants"]) == {"Lily", "Fig"}

    tasks = await call(instance, "soil_mate_plant_tasks", days=7)
    assert all("upcoming" in p for p in tasks.data["plants"])

    recorded = await call(
        instance, "soil_mate_record_care", plant="skrzydłokwiat", action="watering"
    )
    assert recorded.data == {"recorded": "watering", "plant": "Lily"}
    last = ev.last(entry.runtime_data.manager.events("p1"), ev.EventType.WATERING)
    assert last is not None and last.source is ev.EventSource.ASSIST and last.user_id == "u1"

    unknown = await call(instance, "soil_mate_record_care", plant="cactus", action="watering")
    assert unknown.error
