# Decisions log

Small technical decisions made during development. Larger ones are confirmed with the project owner first.
Format: ID, date, decision, reason. Status `proposed` = awaiting owner confirmation.

| ID | Date | Status | Decision | Reason |
|---|---|---|---|---|
| D-001 | 2026-11-29 | accepted | Target current HA contributor docs at contributors.home-assistant.io (developers.home-assistant.io redirects there). | Docs moved; old URLs 301. |
| D-002 | 2026-11-29 | accepted | Domain `plant_care` cannot be used: an existing HACS default integration (AK-O/plant_care, "Plant Care") and a `home-assistant/brands` entry already own it. Owner chose the playful name **Soil Mate**, domain `soil_mate`, repo `soil-mate` (free in brands, core and HACS default on this date). | Two integrations with the same domain cannot be installed side by side and HACS/brands would conflict. |
| D-003 | 2026-11-29 | accepted | Pure computation lives in `core/` with no `homeassistant` imports, enforced by ruff `banned-api` and an import test. | Testability, 90 % coverage gate, executor offloading. |
| D-004 | 2026-11-29 | accepted | Manage the dev environment with `uv`; versions pinned in `pyproject.toml`. | Reproducible local + CI runs. |
| D-005 | 2026-11-29 | accepted | One HA device per plant, attached to the plant's config subentry via `config_subentry_id`. | Since HA 2026.8 a device belongs to one config entry and at most one subentry. |
| D-006 | 2026-11-29 | accepted | Built-in species library stored as JSON data files, one per species, each field with `source` provenance. | Data, not code; diff-friendly; no extra dependency. |
| D-007 | 2026-11-29 | accepted | LLM tools return `llm.ToolResult` and set `integration` to our domain. | Plain-dict results are deprecated since 2026.10. |
| D-008 | 2026-11-29 | accepted | Deleting a generated todo item snoozes that occurrence until the next local day; it reappears earlier only if its severity escalates (e.g. `water_soon` → `water_now`). | Brief asked for both "delete = snooze until next recalculation" and "tasks never come back"; this satisfies the intent of both. |
| D-009 | 2026-11-29 | accepted | Archiving a plant disables its device and entities; history stays in the Store and is readable via `get_status` and diagnostics. "Delete permanently" removes the subentry and its data. | Owner confirmed this is enough. |
| D-010 | 2026-11-29 | accepted | Real-data fixtures are pulled read-only through the HA MCP server into gitignored `tests/fixtures/raw/`, then anonymized by `tools/` into `tests/fixtures/`. No HA token is stored for development. | No new access path to the owner's home. |
| D-011 | 2026-11-29 | accepted | Runtime credentials for external knowledge sources (OpenPlantbook, optional others) are entered in the integration's config flow, stored in the config entry and redacted in diagnostics. `.env` holds credentials only for development: evaluating APIs in M0 and recording sanitized API responses as test fixtures. CI never calls external APIs. | Separates user configuration from developer tooling. |
| D-012 | 2026-11-29 | accepted | Minimum supported Home Assistant version: 2026.11. | Plan uses APIs from 2026.8–2026.11 (subentry device model, `llm.ToolResult`, unit selector, conditional fields). |
| D-013 | 2026-11-29 | accepted | Repository is public from the first commit. | Owner decision. |
| D-014 | 2026-11-29 | accepted | Test the HA layer with the official `pytest-homeassistant` package pinned to the same version as `homeassistant` (2026.11.3), with `-p no:respx`. | `pytest-homeassistant-custom-component` is deprecated and incompatible with HA 2026.11 (httpx2 alias, removed internals). |
| D-015 | 2026-11-29 | accepted | Use `probatio` directly for schemas (`import probatio`). | HA 2026.11 depends on probatio and aliases voluptuous to it; verified in the installed source. |
| D-016 | 2026-11-29 | accepted | Real-data fixtures: hourly mean/min/max for soil moisture, conductivity and soil temperature, raw soil-moisture states, air humidity/temperature; UTC epoch seconds shifted by a private whole-day offset; no time zone. Raw conductivity/temperature are not stored (they report far more often and the hourly statistics are sufficient). | Size (~1.8 MB) and privacy. |
| D-017 | 2026-11-29 | accepted | Wet anchor = high percentile (start: 75th) of post-drainage plateaus (median level 4–12 h after watering) over recent cycles, never the raw peak. Percentile tuned by backtest in M2. | M0 data: peaks are short spikes; plateaus vary up to 2× between cycles of one pot. |
| D-018 | 2026-11-29 | accepted | Watering detection works on outlier-filtered data (Pflanzenmonitor Plus floor rule or a short median) and treats an abrupt sustained drop as a sensor/pot change, not drying. | M0 data: single dropout readings in every sensor; sensors reseated. |
| D-019 | 2026-11-29 | accepted | Do not add Perenual in v1; revisit only as a v2 bring-your-own-key adapter. | Terms of service forbid redistribution and derivative use; free tier covers species 1–3000 only. |
| D-020 | 2026-11-29 | accepted | Built-in species library data licensed CC BY 4.0, code MIT (stated in README and THIRD_PARTY_NOTICES). | Text is our own wording; CC BY lets others reuse it with attribution, and matches the GBIF backbone licence we attribute. |
| D-021 | 2026-11-29 | accepted | Ship brand images in `custom_components/soil_mate/brand/` (M6) instead of a `home-assistant/brands` PR; HACS `brands` check ignored in CI. | HA 2026.11 serves bundled brand images for custom integrations. |
| D-022 | 2026-11-29 | accepted | Manifest `integration_type: service`, `categories: [garden_plants]`, `single_config_entry: true`, `after_dependencies: [recorder]`. | Matches the core `plant` integration's category; one global entry with plant subentries. |
| D-023 | 2026-11-29 | accepted | Ruff `E501` is off; `ruff format` owns line length (100). | Avoids conflicts between formatter and linter. |
| D-024 | 2026-11-30 | accepted | OpenPlantbook is an optional input only for species temperature ranges. Air humidity and EC ranges, watering style and dormancy come from the built-in library. Its values are never committed to the repo until the data terms are confirmed; local dev responses stay in gitignored `tests/fixtures/raw/`. | M0 check: humidity 30–85 % and EC 350–2000 µS/cm for almost every species, templated care texts, cultivars identical to the species, no data licence in docs or responses. |
| D-025 | 2026-11-30 | accepted | Until learned thresholds exist (M2), the status uses only cautious fallback levels per watering style (keep_moist 25 %, top_dry 20 %, mostly_dry 15 %) and produces "check the soil", never "water". A per-plant manual level overrides it. | Brief §6.2: before 2 cycles a cautious absolute threshold and "check soil" tasks. |
| D-026 | 2026-11-30 | accepted | Plant entities live on one device per plant subentry (`config_subentry_id`); global entities (to-do list, tasks today) live on a service device of the main entry. | One device per subentry rule; global entities belong to no plant. |
| D-027 | 2026-11-30 | accepted | Plant reconfigure is a menu (sensors and area, species, care profile and threshold, archive). Any plant change reloads the entry through an update listener; flows use `async_update_and_abort`. | Subentries have no options flow; `async_update_reload_and_abort` refuses entries with update listeners. |
| D-028 | 2026-11-30 | accepted | To-do item summaries are built from translated task labels (`selector.task_type`) plus the plant name, in the HA language. | Todo items are plain text; this keeps wording in the translation files. |
| D-029 | 2026-11-30 | accepted | A species outside the library starts on the cautious default profile marked unverified. OpenPlantbook temperatures (if configured) are cached and used only after the user accepts them in the care step. | Brief §5: unverified profiles do not affect tasks before acceptance. |
| D-030 | 2026-11-30 | accepted | The unassigned-soil-sensor check ignores disabled entities and platforms that mirror other sensors (Olen plant, template, group, min_max, filter, statistics, derivative, utility_meter); it can be turned off in the options. | Mirrors also have device class moisture and would be false reports. |
| D-031 | 2026-11-30 | accepted | Library: where sources only say "winter", dormancy months are Nov–Feb; where they give no humidity number, the floor is an assumption. Both are written in the field's note. Temperature ranges follow good-growth ranges, not survival limits. | Honest provenance; warnings should come before damage. |
| D-032 | 2026-11-30 | accepted | A manual watering or fertilizing within ±6 h of a detected one confirms it instead of adding a second event. | Brief §6.3. |
| D-033 | 2026-11-30 | accepted | Assigning a soil sensor already used by another active plant needs an explicit "allow sharing" in the flow and raises a Repairs issue while shared. | Brief §4 (two plants shared a sensor for months). |

## v2 ideas (do not implement in v1)

Collected during development; see the owner's brief for the initial list.

- Perenual as an optional bring-your-own-key `KnowledgeSource` (see D-019).
- Sensor dropout statistics as a sensor-health signal (frequent single-reading dropouts often precede battery or contact problems).
