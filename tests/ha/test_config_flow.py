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
    entry = MockConfigEntry(domain=DOMAIN, data={}, options={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    base = {"calendar_days": 7}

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
    assert (
        entry.options["calendar_days"] == 7 and entry.options["openplantbook_client_secret"] == "y"
    )


async def test_options_flow_saves_every_field(hass: HomeAssistant) -> None:
    """Every field of the options form is stored, and shown again with its value (v0.8.0 lost
    `summary_ai`: the form had the field but the saved options did not)."""
    entry = MockConfigEntry(domain=DOMAIN, data={}, options={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    values = {
        "calendar_days": 10,
        "routine_tasks": False,
        "air_warnings": False,
        "photos": False,
        "anomalies": ["weak_watering"],
        "ai_task_entity": "ai_task.helper",
        "summary_ai": True,
        "summary_time": "07:30:00",
        "task_language": "pl",
        "openplantbook_client_id": "",
        "openplantbook_client_secret": "",
    }
    result = await hass.config_entries.options.async_init(entry.entry_id)
    fields = {str(key) for key in result["data_schema"].schema}
    assert fields == set(values)  # a new field needs a value here and a key in the options
    result = await hass.config_entries.options.async_configure(result["flow_id"], values)
    assert result["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert {key: entry.options[key] for key in values} == values

    result = await hass.config_entries.options.async_init(entry.entry_id)
    suggested = {
        str(key): (key.description or {}).get("suggested_value")
        for key in result["data_schema"].schema
    }
    assert suggested["summary_ai"] is True and suggested["summary_time"] == "07:30:00"


async def test_options_form_shows_summary_ai_off_by_default(hass: HomeAssistant) -> None:
    entry = MockConfigEntry(domain=DOMAIN, data={}, options={})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    result = await hass.config_entries.options.async_init(entry.entry_id)
    suggested = {
        str(key): (key.description or {}).get("suggested_value")
        for key in result["data_schema"].schema
    }
    assert suggested["summary_ai"] is False
