# CLAUDE.md

Home Assistant custom integration (HACS) that turns species knowledge + soil sensor data into concrete
plant care tasks. Public repo `rumil/soil-mate`. Name "Soil Mate", domain `soil_mate`
(`plant_care` was taken, see D-002 in `docs/decisions.md`).

Private context (owner's environment, original brief) lives in `CLAUDE.local.md` and `.private/`
(both gitignored). Read `.private/brief.pl.md` before starting a new milestone.

## Commands

Environment is managed with `uv` (Python 3.14, as required by HA 2026.11). HA tests use the official
`pytest-homeassistant` package pinned to the same version as `homeassistant` (not the deprecated
`pytest-homeassistant-custom-component`); bump both together.

- Install: `uv sync`
- All tests: `uv run pytest`
- One file: `uv run pytest tests/core/test_forecast.py -q`
- Core coverage (gate ≥ 90%): `uv run pytest tests/core --cov=custom_components/soil_mate/core --cov-fail-under=90`
- Lint / format: `uv run ruff check . && uv run ruff format --check .`
- Types: `uv run mypy custom_components tools`
- Rebuild anonymized fixtures from raw MCP dumps (owner's request only): `uv run python -m tools.fixtures build`
- Privacy check of committed fixtures: `uv run python -m tools.fixtures check` (also part of pytest)
- Backtest on committed fixtures (from M2): `uv run python -m tools.backtest`
- hassfest and HACS validation run only in CI (GitHub Actions).

Before calling a step done: ruff, mypy and pytest pass locally.

## Repo layout (target)

- `custom_components/soil_mate/` – HA layer: config flow, coordinator, entities, services, LLM API, diagnostics.
- `custom_components/soil_mate/core/` – pure computation (smoothing, event detection, thresholds,
  forecast, anomalies, task generation). **No `homeassistant` imports here** (enforced by ruff
  banned-api + a test). Inputs/outputs are plain dataclasses; time is always passed in, never read.
- `custom_components/soil_mate/knowledge/` – `KnowledgeSource` adapters (library, OpenPlantbook, GBIF, AI Task) and profile safety rules.
- `custom_components/soil_mate/library/` – built-in species profiles (data, JSON), each with sources.
- `tests/core/` pure unit tests; `tests/ha/` tests using `pytest-homeassistant-custom-component`.
- `tests/fixtures/` anonymized real data + synthetic scenarios. `tests/fixtures/raw/` is gitignored.
- `tools/` – fixture anonymizer, synthetic curve generator, backtest.
- `docs/architecture.md`, `docs/decisions.md` (log every small technical decision there), `docs/ha-assumptions.md`.

## Code conventions

- English for code, comments, identifiers, docs. UI strings in `strings.json` + `translations/en.json` and `pl.json`.
- Python typed throughout (mypy strict on `core/`). Ruff defaults from `pyproject.toml`.
- Follow current HA contributor docs (contributors.home-assistant.io; developers.* redirects there).
  Verify against the pinned HA version, not memory. Known recent changes to respect:
  schema validation may be Probatio rather than voluptuous (verify on the pinned version);
  LLM tools return `llm.ToolResult` and set `integration`; one device per config subentry
  (`config_subentry_id`); always pass `config_entry` to `DataUpdateCoordinator`.
- Never block the event loop: recorder/statistics queries via `get_instance(hass).async_add_executor_job`,
  heavy core computation via executor.
- Entities change state only on meaningful change; large/volatile attributes go in `_unrecorded_attributes`.
- Persisted data only via versioned `helpers.storage.Store` subclasses with migrations.
- Every "smart" feature has a global and per-plant toggle and a simple deterministic fallback.
- Care recommendations never adapt to the user's past habits. Learning is allowed only for sensor/pot
  physics (wet anchor, drying rate) and detection calibration.
- Low confidence ⇒ "check soil" task, never "water", except below the absolute safety floor per watering
  style (D-035, owner's decision): confirmed for 1 h it gives "water now" even while learning.
  Never emit a watering task while soil is clearly above threshold.

## Home Assistant access (owner's production home) – READ ONLY

- MCP (ha-mcp) may be used only with read tools: state, entity/device/registry reads, history,
  statistics, search, config reads, logs.
- Never call services/actions, control devices, create/modify/delete entities, automations, scripts,
  helpers, dashboards, integrations, files, backups, todo items, calendar events; never restart/reload.
  This includes "test" or "temporary" changes.
- If unsure whether a tool writes, treat it as writing and do not use it.
- Anything that needs a change in HA: describe exactly what and why, then wait. The owner does it.
- The owner deploys (GitHub release → HACS). We prepare releases and notes only.

## Public repo hygiene

- Never commit tokens, URLs/IPs, entity_ids, device names/MACs, area/room names, person names or any
  data about the owner's home. Real data enters the repo only through the anonymizer
  (`plant_a`, `plant_b`…, shifted timestamps, species kept).
- Fixtures are refreshed only when the owner asks. CI uses only committed data.
- Secrets only in `.env` (gitignored). Diagnostics must redact API keys.
- Third-party code: prefer own implementation; any borrowed code goes into `THIRD_PARTY_NOTICES.md`
  (MIT: keep copyright; Apache-2.0: keep license + NOTICE, mark changes). Never copy species database content.

## Workflow

- One branch per milestone (M0…M6), finished with a PR. PR body = report the owner can decide on without
  reading code: what was done, test + backtest results vs acceptance criteria, deviations from brief.
- CI green before merge. After merge: semver tag + release notes; pre-1.0 releases marked pre-release.
- After the owner installs a release: read HA logs and the integration's entity states via MCP (read only) and report.
- New v2 ideas go to the "v2 ideas" list in `docs/decisions.md`, not into v1 scope.
- Ask about unclear or contradictory requirements; don't assume silently.
