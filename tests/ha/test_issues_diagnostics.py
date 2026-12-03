"""Repairs issues and diagnostics."""

from __future__ import annotations

from collections.abc import Callable

from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir
from pytest_homeassistant.common import MockConfigEntry

from custom_components.soil_mate.const import DOMAIN
from custom_components.soil_mate.diagnostics import async_get_config_entry_diagnostics
from custom_components.soil_mate.knowledge.library import LIBRARY_DIR

from .conftest import FakeSensor, plant_subentry


async def test_shared_sensor_issue_only(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
) -> None:
    """A sensor shared by plants is Soil Mate's own configuration; sensors outside it are not
    (D-074). An issue left by an older version about unassigned sensors goes away."""
    shared = make_sensor("a1")
    lonely = make_sensor("b2")
    ir.async_create_issue(
        hass,
        DOMAIN,
        "unassigned_soil_sensors",
        is_fixable=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key="unassigned_soil_sensors",
        translation_placeholders={"entities": lonely.entities["moisture"]},
    )
    entry = make_entry(
        plant_subentry(
            "One", sensors={"soil_moisture": shared.entities["moisture"]}, subentry_id="p1"
        ),
        plant_subentry(
            "Two", sensors={"soil_moisture": shared.entities["moisture"]}, subentry_id="p2"
        ),
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    registry = ir.async_get(hass)
    issue = registry.async_get_issue(DOMAIN, f"shared_soil_sensor_{shared.entities['moisture']}")
    assert issue and issue.translation_placeholders["plants"] == "One, Two"
    assert registry.async_get_issue(DOMAIN, "unassigned_soil_sensors") is None

    sub = entry.subentries["p2"]
    hass.config_entries.async_update_subentry(
        entry, sub, data=sub.data | {"sensors": {"soil_moisture": lonely.entities["moisture"]}}
    )
    await hass.async_block_till_done()
    assert (
        registry.async_get_issue(DOMAIN, f"shared_soil_sensor_{shared.entities['moisture']}")
        is None
    )


async def test_diagnostics_redacts_secrets(
    hass: HomeAssistant,
    make_sensor: Callable[..., FakeSensor],
    make_entry: Callable[..., MockConfigEntry],
) -> None:
    probe = make_sensor("a1")
    entry = make_entry(
        plant_subentry(
            "One", sensors={"soil_moisture": probe.entities["moisture"]}, subentry_id="p1"
        ),
        options={
            "openplantbook_client_id": "id",
            "openplantbook_client_secret": "secret",
        },
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert diag["options"]["openplantbook_client_secret"] == "**REDACTED**"
    assert diag["options"]["openplantbook_client_id"] == "**REDACTED**"
    assert diag["library_species"] == len(list(LIBRARY_DIR.glob("*.json")))
    assert diag["plants"]["p1"]["profile"]["fields"]["watering_style"]["origin"] == "library"
