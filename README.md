# Soil Mate

A Home Assistant integration that turns plant species knowledge and soil sensor readings into
concrete care tasks: when to water (from a forecast of how fast the soil dries, not a fixed
interval), when to fertilize, when the air is too dry, and when a sensor needs attention.

> **Status: early development (M1).** Plants, sensors, species profiles, a to-do list and manual
> care events work. Watering detection, learned thresholds and forecasts arrive in M2. Until
> then a low reading asks you to check the soil; only soil below the absolute safety floor (see
> below) gives "water now". Not recommended for production use yet.

## Goals

- Plant health first. Recommendations never adapt to past watering habits.
- Honest about uncertainty: when unsure, the task is "check the soil", not "water".
- Overwatering is treated as seriously as drying out.
- Everything native to Home Assistant: entities, a to-do list, actions and (later) a calendar and
  an Assist tool. Configured entirely in the UI.
- Every smart feature can be turned off, with a simple, predictable fallback.

## Requirements

- Home Assistant 2026.11 or newer.
- Soil sensors that report moisture (for example MiFlora-type BLE sensors).

## Installation

Install from HACS (Marketplace), restart Home Assistant, then add **Soil Mate** under
*Settings → Devices & services*.

## Adding a plant

On the Soil Mate entry choose **Add plant**:

1. **Name and species.** Search by Latin, English or Polish name. Species from the built-in library
   (six so far, more in M3) work right away. Other species are matched with GBIF and start with a
   cautious default profile until you accept their data.
2. **Sensor device.** Pick the soil sensor in the pot. Its entities are assigned by device class and
   unit, never by name, and you can correct them. Air sensors are suggested from the plant's area.
3. A soil sensor already used by another plant needs an explicit confirmation and shows up in
   *Repairs* while shared. Soil sensors not assigned to any plant are also reported there (this
   check can be turned off in the options).

Each plant is a device with: `status`, `last watered`, `last fertilized`, `needs attention`,
`learning` (diagnostic), and buttons *mark watered* / *mark fertilized*. Use **Reconfigure** on
the plant to change sensors, species, care profile overrides, the check-soil level, the safety
floor, or to archive it.

### Thresholds before calibration

Sensor percentages differ a lot between pots, so until a pot is calibrated (M2) Soil Mate uses two
fixed levels per watering style:

| Watering style | Check the soil below | Water now below (safety floor) |
|---|---|---|
| Keep slightly moist | 25 % | 15 % |
| Let the top layer dry | 20 % | 10 % |
| Let most of the soil dry | 15 % | 5 % |

The safety floor is soil that is dry in any pot. It counts only after the reading stayed below it
for an hour, so a single dropout reading (MiFlora sensors sometimes report 0–10 % once) cannot
trigger it, and it ends only 3 pp above the floor. Learned thresholds will never go below it. Both
levels can be changed per plant; the check level is never below the floor.

## Tasks (to-do list)

`todo.soil_mate_plant_tasks` holds generated tasks and your own items.

- **Checking off** a generated task completes that occurrence. Watering, fertilizing and similar
  tasks also record the care event, with the person who checked it off. A task never comes back for
  the same occurrence, also after a restart.
- **Deleting** a generated task snoozes it until the next day. It returns earlier only if it gets
  more urgent. Items you add yourself are ordinary to-do items and are never changed by Soil Mate.

## Actions

`soil_mate.record_event`, `update_event`, `delete_event`, `snooze_task` and `get_status`
(returns all plants or one, for scripts, dashboards and assistants).

## Species profiles

Profiles are qualitative and species-level (watering style, sensitivity to overwatering, air
humidity and temperature, rest period, fertilizing, repotting). They are written in our own words
from horticultural sources (botanical gardens and university extension services), each field with
its sources or a note when it is an assumption. Every value shows where it came from:
`library`, `openplantbook`, `ai`, `user` or `default`.

Optional OpenPlantbook credentials (options) are used only for temperature ranges of species
outside the library.

## Development

See [CLAUDE.md](CLAUDE.md) for commands and [docs/](docs/) for architecture and decisions.

## License

Code: MIT. Species library data (`custom_components/soil_mate/library/`): CC BY 4.0.
Taxonomic names via [GBIF](https://www.gbif.org) (GBIF Backbone Taxonomy, CC BY 4.0).
See [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
