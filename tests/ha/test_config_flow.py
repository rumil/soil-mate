"""Tests for the main config flow and entry lifecycle."""

from homeassistant.config_entries import SOURCE_USER, ConfigEntryState
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant.common import MockConfigEntry

from custom_components.soil_mate.const import DOMAIN


async def test_user_flow_creates_entry(hass: HomeAssistant) -> None:
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert result["step_id"] == "user"

    result = await hass.config_entries.flow.async_configure(result["flow_id"], {})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["title"] == "Soil Mate"
    assert result["data"] == {}


async def test_single_instance(hass: HomeAssistant) -> None:
    MockConfigEntry(domain=DOMAIN, data={}).add_to_hass(hass)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": SOURCE_USER})
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "single_instance_allowed"


async def test_setup_and_unload(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.LOADED

    assert await hass.config_entries.async_unload(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_options_flow_validates_openplantbook(hass: HomeAssistant, aioclient_mock) -> None:  # type: ignore[no-untyped-def]
    entry = MockConfigEntry(
        domain=DOMAIN, data={}, options={"stale_hours": 12, "check_unassigned_sensors": True}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    base = {"stale_hours": 6, "check_unassigned_sensors": False}

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], base | {"openplantbook_client_id": "x"}
    )
    assert result["errors"] == {"base": "openplantbook_incomplete"}

    aioclient_mock.post("https://open.plantbook.io/api/v1/token/", status=401)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        base | {"openplantbook_client_id": "x", "openplantbook_client_secret": "y"},
    )
    assert result["errors"] == {"base": "openplantbook_auth"}

    aioclient_mock.clear_requests()
    aioclient_mock.post(
        "https://open.plantbook.io/api/v1/token/", json={"access_token": "t", "expires_in": 86400}
    )
    result = await hass.config_entries.options.async_configure(
        result["flow_id"],
        base | {"openplantbook_client_id": "x", "openplantbook_client_secret": "y"},
    )
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert entry.options["task_language"] == "system"  # default when not chosen
    await hass.async_block_till_done()
    assert entry.options["stale_hours"] == 6 and entry.options["openplantbook_client_secret"] == "y"
