# Home Assistant assumptions

What this integration relies on in Home Assistant. Only things that would break silently when HA
changes. Update with every change; review against each HA release.

**Tested with:** HA 2026.11.3 (CI and local). **Minimum version:** 2026.11.0 (`hacs.json`).

| Assumption | Where | Verified by |
|---|---|---|
| Schema validation uses `probatio` (`import probatio`; voluptuous is only an alias) | config flow, services, LLM tools | installed HA 2026.11.3 source |
| Tests use the official `pytest-homeassistant` package matching the HA version; `-p no:respx` so HA installs its httpx alias first; `hass` enables custom integrations | `pyproject.toml` | `tests/ha/` |
| `pytest-homeassistant-custom-component` is deprecated and broken from 2026.11 | – | upstream README |
| Custom integrations may ship brand images in `custom_components/<domain>/brand/` (`icon.png`, `logo.png`, `dark_*`, `@2x`) | `brand/` (M6) | `homeassistant/components/brands` |
| Manifest `categories` (e.g. `garden_plants`) is validated by hassfest; HACS warns when missing | `manifest.json` | CI hassfest + HACS |
| Recorder `statistics_during_period(hass, start, end, ids, "hour", units, {"mean","min","max"})` is synchronous; call via `get_instance(hass).async_add_executor_job` | history bootstrap (M2) | to be covered by tests in M2 |
| Raw recorder history is kept ~10 days by default (`purge_keep_days`); long-term statistics are kept indefinitely | history bootstrap (M2) | observed |
| Subentry APIs `async_add_subentry` / `async_update_subentry` / `async_remove_subentry` exist and call update listeners; `async_add_entities(..., config_subentry_id=...)` attaches entities and device to a subentry | M1 | to be covered by tests in M1 |
| `device_registry.async_get_device` is forbidden in new code; use `async_get_device_by_identifier` | M1 | to be covered by tests in M1 |
| LLM tools return `llm.ToolResult` and set `integration` | M5 | to be covered by tests in M5 |
