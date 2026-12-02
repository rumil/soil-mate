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
| Recorder `statistics_during_period(hass, start, end, ids, "hour", units, {"mean","min","max"})` is synchronous; call via `get_instance(hass).async_add_executor_job`; rows carry `start` as a UTC timestamp | `history.py` | `tests/ha/test_learning.py` (real recorder, imported statistics) |
| Raw recorder history is kept ~10 days by default (`purge_keep_days`); long-term statistics are kept indefinitely | history bootstrap (M2) | observed |
| Subentry APIs `async_add_subentry` / `async_update_subentry` / `async_remove_subentry` call update listeners; removing a subentry removes its device; `async_add_entities(..., config_subentry_id=...)` attaches entities and device to a subentry | `__init__.py`, platforms | `tests/ha/test_plants.py` (archive, remove), `test_subentry_flow.py` |
| `ConfigSubentryFlow.async_update_reload_and_abort` raises if the entry has update listeners; we use `async_update_and_abort` + our listener | `config_flow.py` | `tests/ha/test_subentry_flow.py` |
| Issue registry `async_create_issue` takes `config_entry_id` but no subentry id (2026.11.3) | `issues.py` | `tests/ha/test_issues_diagnostics.py` |
| `ImageEntity` rotates its access token every 5 min (`TOKEN_CHANGE_INTERVAL`) and writes its state each time | `image.py` (disabled by default, D-077) | installed HA 2026.11.3 source |
| `hass.config.cache_path(...)` is `<config>/.cache/...`, excluded from backups; `hass.http.async_register_static_paths([StaticPathConfig(url, dir, cache_headers=True)])` serves files without auth, once per run (no unregister) | `photos.py` | installed HA 2026.11.3 source, `tests/ha/test_photos.py` |
| Entity service calls set the entity context, so `self._context.user_id` identifies who pressed a button | `button.py` | `tests/ha/test_plants.py` |
| `async_get_translations(hass, language, "selector", [domain])` returns flattened `component.<domain>.selector.<key>.options.<value>` keys | `manager.py`, `texts.py` | `tests/ha/test_plants.py` (task summary) |
| Setting a device `disabled_by=INTEGRATION` disables its entities; clearing it re-enables them | archiving in `__init__.py` | `tests/ha/test_plants.py::test_archive_disables_device_and_hides_tasks` |
| `device_registry.async_get_device` raises for custom integrations; use `async_get_device_by_identifier(identifier, config_entry_id)` | `__init__.py` | all HA tests |
| LLM tools return `llm.ToolResult` and set `integration` | M5 | to be covered by tests in M5 |
| The coordinator's interval refresh runs as a config-entry background task: tests must use `async_block_till_done(wait_background_tasks=True)` when the refresh awaits an executor job | `coordinator.py` | `tests/ha/test_learning.py` |
| `async_import_statistics` requires `mean_type` and `unit_class` in the metadata from 2026.11 | tests only | `tests/ha/test_learning.py` |
| The `calendar.get_events` action returns all-day events with `date` start/end; `CalendarEntity.event` is the next upcoming event | `calendar.py` | `tests/ha/test_learning.py` |
| `frontend.add_extra_js_url` needs the frontend loaded (it is in `after_dependencies`); the cards are registered only when `frontend` is set up, served from `/soil_mate/frontend/` | `cards.py` | `tests/ha/test_cards.py` |
| Websocket subscriptions: `websocket_api.async_register_command`, `connection.subscriptions[msg_id]` holds the unsubscribe callback, `event_message` pushes updates | `cards.py` | `tests/ha/test_cards.py` |
| Cards: `ha-card`, `ha-icon` and `ha-form` with `device`, `area`, `select`, `number` and `boolean` selectors exist in the frontend; `hass-more-info` with `entityId` opens an entity's dialog; `window.customCards` lists cards in the picker | `cards/src/` | not testable in CI; check on the first install |
| Removing an entity from the entity registry in `async_migrate_entry` (before platforms load) leaves no orphaned entity | `__init__.py` | `tests/ha/test_migration.py` |
