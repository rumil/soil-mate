# Architecture

Soil Mate turns species knowledge and soil-sensor readings into concrete plant care tasks. This
document describes the target design for v1; milestones fill it in step by step.

## Principles

- Plant health first. Care recommendations never adapt to the user's past habits. Learning is
  allowed only for sensor and pot physics (wet anchor, drying rate) and detection calibration.
- Low confidence means a "check the soil" task, never "water". The one exception is the absolute
  safety floor per watering style (D-035): below it, held for an hour, the soil is dry in any pot,
  so the status is "water now" even while learning. No watering task while the soil is clearly
  above the threshold. Overwatering is treated as seriously as drying out.
- Every smart feature has a global and per-plant switch and a simple deterministic fallback.
- No cloud dependency for core operation. External knowledge sources are optional and cached.

## Layers

```
Home Assistant
 ├─ config entry (global settings) ── subentry per plant (one device per plant)
 ├─ PlantCoordinator (per plant)      ← sensor state changes (debounced) + every 30 min
 │    ├─ PlantSource                   SensorSource; EstimatedSource for plants without a sensor (M3, D-047)
 │    ├─ history bootstrap             recorder + long-term statistics (up to 120 days)
 │    └─ core.* (executor)             pure computation, no HA imports
 ├─ TaskManager (global)              cards, calendar, global sensors, events
 ├─ KnowledgeResolver                 library → accepted generated profile → user overrides
 │    └─ KnowledgeSource adapters      built-in library, GBIF, OpenPlantbook, AI Task
 ├─ Store (versioned, migrations)     care events, anchors, drying profile, task state, sensor assignments
 └─ LLM API, services, diagnostics, repairs
```

### `core/` (pure Python)

Smoothing and outlier rejection, watering and fertilizing detection, watering threshold
(wet anchor × watering-style coefficient, clamped by hard safety bounds), drying forecast with a
baseline model for comparison, anomalies, season handling and task generation. Inputs and outputs
are frozen dataclasses; the current time is always an argument. Enforced by a ruff banned-api rule
and a test.

### Plants, devices and sensors

- One config subentry of type `plant` per plant, one device per subentry (`config_subentry_id`).
- Sensors are attached by picking a device; its entities are assigned by `device_class`, unit and
  `state_class`, never by entity names. The user can correct the assignment on the next step.
- Sensor assignments are stored with validity periods, so moving a sensor to another plant keeps the
  history with the plant it belonged to. Wet anchor and drying profile belong to the plant and pot.
- Per-plant settings change through the subentry reconfigure flow (subentries have no options flow).

### Tasks

- Every generated task has a stable key, for example `plant:<id>:water:<cycle start event id>`, so a
  task cannot be duplicated and cannot come back after it was checked off, including after a restart.
- A needed task stays visible until it is done or no longer needed; there is no snoozing (D-081,
  replaces D-008). Up to 0.7 the tasks were also a to-do list.
- Each task carries the status it stands for (`need`). The coordinator's last step, `resolve()`,
  drops the needs of checked-off tasks from the status (they stay in `reasons`) and falls back to
  the soil's state without a task (`base`); *needs attention* means an open task (D-092).

## State of the implementation

- M1: plants and lifecycle, sensor assignment, species library (6 species), GBIF, OpenPlantbook
  adapter with cache, Store, status with the cautious fallback only (D-025), to-do list (removed in
  0.8, D-081), services,
  Repairs, diagnostics.
- M2: history from recorder statistics (`history.py`), watering detection (`core/detection.py`),
  cycles, wet anchor and thresholds (`core/cycles.py`, `core/limits.py`), forecast with the
  Pflanzenmonitor Plus baseline (`core/forecast.py`), per-pot analysis (`core/pot.py`), calendar,
  backtest (`tools/backtest.py`), synthetic curves (`tools/synthetic.py`), reference candidates
  (`tools/reference.py`).
- M3: air (`core/air.py`), routines (`core/routines.py`), plants without a sensor
  (`core/manual.py`), library of 40 species.
- M4: anomalies (`core/anomalies.py`), event entity and bus events. M7 keeps only the plant-care
  anomalies (D-073).

## Data flow for one recalculation

1. The plant coordinator reads new hourly statistics of the plant's soil sensor periods (120 days
   at startup, the last 6 hours afterwards) into an in-memory cache.
2. `core.pot.analyze` runs in the executor: detection, cycles, anchor, threshold, forecast.
3. New detections are stored as care events (deleted ones are remembered and skipped).
4. `core.status.evaluate` runs in the loop with the live reading: status and task candidates,
   diffed against stored task state.
5. Entities update only on meaningful change (next watering moves by >= 2 h, drying rate by
   0.3 %/day); volatile details are excluded from the recorder.

## Credits for ideas

Ideas, not code, from: Pflanzenmonitor Plus (hourly-statistics watering detection with outlier
floor, cycle-based baseline forecast, learning status, AI-suggestion safety rules), Adaptive Plant
(fertilizer/watering sync, notification blueprint shape), Plant Monitor Plus (service responses),
HA-Plant-Monitor (device-based entity mapping), Smart Plants (sensor roles, stale sensors),
Ha Planta (task types, today/upcoming split), Olen/homeassistant-plant (plant as a device).
See `docs/research/m0-review.md`.
