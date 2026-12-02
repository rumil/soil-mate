# Integration Quality Scale review

Self-assessment against the Home Assistant Integration Quality Scale (target in the brief: Silver,
where the rules make sense for a custom integration). Status as of v0.13.0.

## Bronze

| Rule | Status | Notes |
|---|---|---|
| action-setup | done | Actions are registered in `async_setup` (`services.py`). |
| appropriate-polling | done | 30-minute coordinator plus sensor state changes (debounced 90 s). |
| brands | done | Bundled in `custom_components/soil_mate/brand/` (HA 2026.11 serves them). |
| common-modules | done | `coordinator.py`, `entity.py`. |
| config-flow | done | UI only; plants are config subentries. |
| config-flow-test-coverage | done | `tests/ha/test_config_flow.py`, `test_subentry_flow.py`, `test_care.py`. |
| dependency-transparency | done | No third-party requirements. |
| docs-actions, docs-high-level-description, docs-installation-instructions, docs-removal-instructions | done | README. |
| entity-event-setup | done | Listeners are attached in `async_added_to_hass` and removed with the entity. |
| entity-unique-id, has-entity-name | done | |
| runtime-data | done | `entry.runtime_data`. |
| test-before-configure, test-before-setup | done | OpenPlantbook credentials are validated in the options flow; setup does not depend on the network. |
| unique-config-entry | done | `single_config_entry`. |

## Silver

| Rule | Status | Notes |
|---|---|---|
| action-exceptions | done | `ServiceValidationError` with translations for unknown plants, events, dates and missing AI Task entity. |
| config-entry-unloading | done | Stores saved on unload; listeners, LLM API and timers unregistered. |
| docs-configuration-parameters | done | README: options, plant steps. |
| docs-installation-parameters | done | |
| entity-unavailable | done | Plant entities follow the coordinator; a soil sensor without a value keeps the plant's last known level (attribute `no_data_since`), or the status `no_data` when nothing is known (D-072). |
| integration-owner | done | `codeowners` in the manifest. |
| log-when-unavailable | partial | The integration itself does not talk to devices; OpenPlantbook and the summary log failures once per attempt. |
| parallel-updates | done | `PARALLEL_UPDATES = 0` on all platforms (no device I/O). |
| reauthentication-flow | not applicable | OpenPlantbook credentials are optional and edited in the options. |
| test-coverage | done | Core 99 %; HA layer covered by scenario tests. |

## Gold and above (selected)

| Rule | Status | Notes |
|---|---|---|
| diagnostics | done | Secrets, user ids and notes redacted. |
| entity-translations, exception-translations, icon-translations | done | EN and PL, checked by `tools/translations.py`. |
| reconfiguration-flow | done | Plant reconfigure menu. |
| repair-issues | done | A soil sensor shared by plants (D-074). |
| devices | done | One device per plant subentry, plus a service device. |
| discovery | not applicable | Plants are not discoverable. |
| docs-examples, docs-use-cases, docs-troubleshooting | partial | `docs/dashboard.md`, blueprint; troubleshooting grows with reports. |
