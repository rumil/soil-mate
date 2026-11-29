# Soil Mate

A Home Assistant integration that turns plant species knowledge and soil sensor readings into
concrete care tasks: when to water (from a forecast of how fast the soil dries, not a fixed
interval), when to fertilize, when the air is too dry, and when a sensor needs attention.

> **Status: early development (M0).** The integration installs and creates its config entry, but
> does nothing useful yet. Do not install it on a production system.

## Goals

- Plant health first. Recommendations never adapt to past watering habits.
- Honest about uncertainty: when unsure, the task is "check the soil", not "water".
- Overwatering is treated as seriously as drying out.
- Everything native to Home Assistant: entities, a to-do list, a calendar, actions and an
  Assist tool. Configured entirely in the UI.
- Every smart feature can be turned off, with a simple, predictable fallback.

## Requirements

- Home Assistant 2026.11 or newer.
- Soil sensors that report moisture (for example MiFlora-type BLE sensors).

## Development

See [CLAUDE.md](CLAUDE.md) for commands and [docs/](docs/) for architecture and decisions.

## License

Code: MIT. See [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
