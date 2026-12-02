"""Plant subentry flow: add, species search, sensor assignment, reconfigure."""

from __future__ import annotations

from collections.abc import Callable
from datetime import timedelta

from homeassistant.config_entries import SOURCE_RECONFIGURE, SOURCE_USER
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util
from pytest_homeassistant.common import MockConfigEntry
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from custom_components.soil_mate.const import DOMAIN, SUBENTRY_PLANT

from .conftest import FakeSensor, plant_subentry


async def start(hass: HomeAssistant, entry: MockConfigEntry) -> dict:
    return await hass.config_entries.subentries.async_init(
        (entry.entry_id, SUBENTRY_PLANT), context={"source": SOURCE_USER}
    )


async def test_add_plant_from_library_with_device(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
) -> None:
    probe = make_sensor("a1", area_name="Studio")
    air = make_sensor("air", area_name="Studio")
    del air
    entry = make_entry()
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await start(hass, entry)
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "user"
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"name": "Lily", "species_query": "skrzydłokwiat"}
    )
    assert result["step_id"] == "species"
    options = result["data_schema"].schema["species"].config["options"]
    assert options[0]["value"] == "lib:spathiphyllum"
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"species": "lib:spathiphyllum"}
    )
    assert result["step_id"] == "device"
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"device": probe.device_id}
    )
    assert result["step_id"] == "sensors"
    suggested = {
        str(k): k.description["suggested_value"]
        for k in result["data_schema"].schema
        if k.description
    }
    assert suggested["soil_moisture"] == probe.entities["moisture"]
    assert suggested["conductivity"] == probe.entities["conductivity"]
    assert suggested["soil_temperature"] == probe.entities["temperature"]
    # The device's area is asked like for any new device, not used by Soil Mate (D-097).
    studio = ar.async_get(hass).async_get_area_by_name("Studio")
    assert studio is not None and suggested["device_area"] == studio.id
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {
            "device_area": studio.id,
            "soil_moisture": probe.entities["moisture"],
            "conductivity": probe.entities["conductivity"],
        },
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    plants = entry.get_subentries_of_type(SUBENTRY_PLANT)
    assert len(plants) == 1 and plants[0].data["species_id"] == "spathiphyllum"
    assert plants[0].data["sensors"] == {
        "soil_moisture": probe.entities["moisture"],
        "conductivity": probe.entities["conductivity"],
    }
    # The device got its area when it was created, so every entity id carries it alike.
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, plants[0].subentry_id), entry.entry_id
    )
    assert device is not None and device.area_id == studio.id
    ids = [e.entity_id for e in er.async_entries_for_device(er.async_get(hass), device.id)]
    assert ids and all(i.split(".", 1)[1].startswith("studio_lily_") for i in ids), ids


async def test_shared_sensor_needs_confirmation(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
) -> None:
    probe = make_sensor("a1")
    entry = make_entry(
        plant_subentry("First", sensors={"soil_moisture": probe.entities["moisture"]})
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    result = await start(hass, entry)
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"name": "Pilea"}
    )
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"species": "lib:pilea_peperomioides"}
    )
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], {})
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"soil_moisture": probe.entities["moisture"]}
    )
    assert result["errors"] == {"base": "sensor_in_use"}
    assert result["description_placeholders"]["plant"] == "First"
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"soil_moisture": probe.entities["moisture"], "allow_shared": True}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()  # the reload that adds the plant ends before teardown


async def test_unknown_species_via_gbif_and_custom(
    hass: HomeAssistant,
    make_entry: Callable[..., MockConfigEntry],
    aioclient_mock: AiohttpClientMocker,
) -> None:
    aioclient_mock.get(
        "https://api.gbif.org/v2/species/match",
        json={
            "usage": {
                "key": 1,
                "name": "Alocasia amazonica André",
                "canonicalName": "Alocasia amazonica",
                "rank": "SPECIES",
            },
            "diagnostics": {"matchType": "EXACT"},
        },
    )
    entry = make_entry()
    assert await hass.config_entries.async_setup(entry.entry_id)
    result = await start(hass, entry)
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"name": "Alocasia", "species_query": "Alocasia amazonica"}
    )
    values = [o["value"] for o in result["data_schema"].schema["species"].config["options"]]
    assert values == ["gbif:1", "custom"]
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"species": "gbif:1"}
    )
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], {})
    result = await hass.config_entries.subentries.async_configure(result["flow_id"], {})
    # No soil sensor: the pot step comes right away, since the estimate depends on it (D-064).
    assert result["step_id"] == "pot"
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"pot_diameter_cm": 14, "pot_material": "terracotta"}
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    data = entry.get_subentries_of_type(SUBENTRY_PLANT)[0].data
    assert data["species_id"] is None and data["scientific_name"] == "Alocasia amazonica"
    assert data["pot_diameter_cm"] == 14 and data["pot_material"] == "terracotta"

    aioclient_mock.clear_requests()
    aioclient_mock.get("https://api.gbif.org/v2/species/match", status=500)
    result = await start(hass, entry)
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"name": "Mystery"}
    )
    values = [o["value"] for o in result["data_schema"].schema["species"].config["options"]]
    assert values == ["custom"]
    # The new plant reloads the entry in the background; unload it so no timer outlives the test
    # (the calendar schedules its next update; this was flaky depending on the wall clock).
    await hass.async_block_till_done()
    assert await hass.config_entries.async_unload(entry.entry_id)


async def reconfigure(hass: HomeAssistant, entry: MockConfigEntry, option: str) -> dict:
    result = await hass.config_entries.subentries.async_init(
        (entry.entry_id, SUBENTRY_PLANT),
        context={"source": SOURCE_RECONFIGURE, "subentry_id": "p1"},
    )
    assert result["type"] is FlowResultType.MENU
    return await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"next_step_id": option}
    )


async def test_reconfigure_care_species_sensors_archive(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
) -> None:
    probe = make_sensor("a1")
    entry = make_entry(
        plant_subentry(
            "Lily", sensors={"soil_moisture": probe.entities["moisture"]}, subentry_id="p1"
        )
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await reconfigure(hass, entry, "care")
    assert "keep_moist" in result["description_placeholders"]["profile"]
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"temperature_max": 18}
    )
    assert result["errors"] == {"temperature_max": "invalid_value"}
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"manual_threshold": 22, "water_now_below": 23}
    )
    assert result["errors"] == {"water_now_below": "floor_above_threshold"}
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {"watering_style": "top_dry", "manual_threshold": 22, "water_now_below": 12},
    )
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    data = entry.subentries["p1"].data
    assert data["overrides"] == {"watering_style": "top_dry"} and data["manual_threshold"] == 22
    assert data["water_now_below"] == 12
    assert entry.runtime_data.manager.plant("p1").safety_floor == 12
    profile = entry.runtime_data.manager.profile(entry.runtime_data.manager.plant("p1"))
    assert profile.origin("watering_style").value == "user"

    result = await reconfigure(hass, entry, "change_species")
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"species_query": "fiddle leaf"}
    )
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"species": "lib:ficus_lyrata"}
    )
    assert result["type"] is FlowResultType.ABORT
    await hass.async_block_till_done()
    assert entry.subentries["p1"].data["species_id"] == "ficus_lyrata"

    other = make_sensor("b2")
    result = await reconfigure(hass, entry, "sensors")
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"soil_moisture": other.entities["moisture"]}
    )
    assert result["type"] is FlowResultType.ABORT
    await hass.async_block_till_done()
    manager = entry.runtime_data.manager
    soil = [a for a in manager.store.assignments if a.role.value == "soil_moisture"]
    assert [a.entity_id for a in soil] == [probe.entities["moisture"], other.entities["moisture"]]
    assert soil[0].end is not None and soil[1].end is None

    result = await reconfigure(hass, entry, "archive")
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"archived": True}
    )
    await hass.async_block_till_done()
    assert entry.subentries["p1"].data["archived"] is True


async def test_reconfigure_care_accepts_external_profile(
    hass: HomeAssistant, make_entry: Callable[..., MockConfigEntry]
) -> None:
    entry = make_entry(
        plant_subentry(
            "Alocasia", species_id=None, scientific_name="Alocasia amazonica", subentry_id="p1"
        )
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    manager = entry.runtime_data.manager
    manager.knowledge.async_put(
        "alocasia amazonica",
        {"openplantbook": {"pid": "alocasia amazonica", "min_temp": 12, "max_temp": 30}},
    )
    assert manager.profile(manager.plant("p1")).verified is False
    result = await reconfigure(hass, entry, "care")
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"external_accepted": True}
    )
    await hass.async_block_till_done()
    manager = entry.runtime_data.manager
    profile = manager.profile(manager.plant("p1"))
    assert (
        profile.verified
        and profile["temperature_min"] == 12
        and profile.origin("temperature_min").value == "openplantbook"
    )


async def test_domain_constant() -> None:
    assert DOMAIN == "soil_mate"


async def test_reconfigure_records_earlier_care(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
) -> None:
    """A repotting done days ago, recorded with its real time (D-095)."""
    probe = make_sensor("a1")
    entry = make_entry(
        plant_subentry(
            "Pilea", sensors={"soil_moisture": probe.entities["moisture"]}, subentry_id="p1"
        )
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    when = dt_util.now() - timedelta(days=3)

    result = await reconfigure(hass, entry, "past_care")
    assert result["type"] is FlowResultType.FORM and result["step_id"] == "past_care"
    future = (dt_util.now() + timedelta(days=1)).strftime("%Y-%m-%d %H:%M:00")
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"], {"event_type": "repotting", "at": future}
    )
    assert result["errors"] == {"at": "event_in_future"}
    result = await hass.config_entries.subentries.async_configure(
        result["flow_id"],
        {"event_type": "repotting", "at": when.strftime("%Y-%m-%d %H:%M:00"), "note": "bigger pot"},
    )
    assert result["type"] is FlowResultType.ABORT and result["reason"] == "event_recorded"
    await hass.async_block_till_done()
    event = entry.runtime_data.manager.events("p1")[-1]
    assert event.event_type.value == "repotting" and event.note == "bigger pot"
    assert abs(event.at - when) < timedelta(minutes=1)
