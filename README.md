# Soil Mate

A Home Assistant integration that turns plant species knowledge and soil sensor readings into
concrete care tasks: when to water (from a forecast of how fast the soil dries, not a fixed
interval), when to fertilize, when the air is too dry, and what other care is due.

> **Status: pre-release (v0.10).** All features of the plan work: watering detection, per-pot thresholds and
> forecasts, plants without a sensor, routine care, air and anomaly warnings, Assist tools, a plant
> summary, species photos, dashboard cards and example blueprints. v0.8 focused on plant health
> only and replaced the to-do list with Soil Mate's own cards (see the release notes). It is being
> tried on real plants before v1.0; expect changes.

## Goals

- Plant health first. Recommendations never adapt to past watering habits.
- Honest about uncertainty: when unsure, the task is "check the soil", not "water".
- Overwatering is treated as seriously as drying out.
- Native to Home Assistant: entities, events, actions, a calendar, Assist and its own dashboard
  cards. Configured entirely in the UI.
- Every smart feature can be turned off, with a simple, predictable fallback.

## Requirements

- Home Assistant 2026.11 or newer.
- Soil sensors that report moisture (for example MiFlora-type BLE sensors).

## Installation

1. In HACS (Marketplace) add `https://github.com/rumil/soil-mate` as a custom repository of type
   *Integration*, and turn on *Show beta versions* for it while Soil Mate is in pre-release.
2. Download Soil Mate and restart Home Assistant.
3. Add **Soil Mate** under *Settings → Devices & services*, then add plants with **Add plant**.

To remove it, delete the integration under *Settings → Devices & services* (this also deletes its
stored events and tasks) and then remove it in HACS.

## Adding a plant

On the Soil Mate entry choose **Add plant**:

1. **Name and species.** Search by Latin, English or Polish name. Species from the built-in library
   (40 common houseplants) work right away. Other species are matched with GBIF and start with a
   cautious default profile until you accept their data.
2. **Sensor device.** Pick the soil sensor in the pot. Its entities are assigned by device class and
   unit, never by name, and you can correct them. Air sensors near the soil sensor are suggested.
   **Area** is the room of the plant's device in Home Assistant, as for any new device (the soil
   sensor's area is suggested). Home Assistant puts it into the new plant's entity IDs, so all of
   them follow one pattern. Soil Mate itself does not use it.
3. A soil sensor already used by another plant needs an explicit confirmation and shows up in
   *Repairs* while shared.
4. **Pot** (only for a plant without a soil sensor, optional): size, material, substrate and light.
   The estimate of when to check the soil depends on it.

Each plant is a device with: `status`, `soil moisture` (the reading, on the plant's own device),
`next watering`, `days to watering` (0 = today), `drying rate`, `last watered`, `last fertilized`,
`fertilizer in soil` (when fertilizing is on),
`needs attention`, `learning` and `watering threshold` (diagnostic), and buttons
*mark watered* / *mark fertilized*. Use **Reconfigure** on the plant to change sensors,
species, care profile overrides, the threshold, the safety floor, or to archive it.
**Reconfigure → Record earlier care** records care done earlier with its real date and time,
for example a repotting a few days ago (a repotting makes the pot learn anew from that moment)
or a watering nobody marked.

## How watering advice works

Sensor percentages are not comparable between pots: the same 20 % can be a light dry-out in one pot
and a deep one in another. Soil Mate therefore learns each pot from its own history.

1. **History.** At startup the integration reads up to 120 days of the soil sensor's hourly
   long-term statistics from the recorder (read only), so a pot can be calibrated on day one.
   It works with any moisture sensor that has a state class (MiFlora sensors do).
2. **Watering detection.** A watering is a clear rise of the hourly maximum over the previous
   hours that the following hours confirm; rises within 12 hours are one watering. Single dropout
   readings (MiFlora sensors sometimes report 0–18 % once) are ignored, slow rises (bottom
   watering) and rises during short data gaps are caught. Detection lags about 3 hours. Detected
   waterings appear as care events; delete a wrong one and it will not come back. Pressing
   *mark watered* near a detected watering confirms it instead of adding a second one.
3. **Wet anchor and threshold.** The anchor is the typical level a few hours after watering
   (the 75th percentile of recent post-drainage plateaus). The watering threshold is the anchor
   times 0.65 (keep slightly moist), 0.5 (let the top layer dry) or 0.3 (let most of the soil dry),
   never below the safety floor and never above 35 / 30 / 20 %. The dry level is never learned
   from history, because it would copy past habits.
4. **Forecast.** When will the reading reach the threshold: earlier cycles of the same pot (recent
   ones weigh more) scaled by how fast the soil dries now, blended with the trend of the last
   three days. The forecast comes with an interval and a confidence (low, medium, high).
   While a pot is still learning, `next watering` shows when the reading reaches the cautious
   level, that is when to *check the soil* (attribute `target: check_soil`, always low confidence).
5. **Resets.** Repotting, changing the soil sensor, or an abrupt sustained drop (sensor moved)
   restart calibration.

Honest limits, measured on real data from six pots: forecasts made two to three days ahead are
off by about 19 hours (median); forecasts a week ahead are off by one to two days. Forecasts tend
to be early rather than late. The thresholds are horticultural rules of thumb applied to a sensor,
not measurements of what a plant needs; check the soil now and then, and set a manual threshold if
a pot needs it.

### Status and tasks

| Status | When | Task |
|---|---|---|
| Check the soil | Learning: reading below the cautious level. Calibrated: watered less than a day ago but still low | Check the soil with a finger: *Dry, watered* or *Still moist, not watering* |
| Water soon | Calibrated: forecast reaches the threshold within 24 h | none yet (calendar shows it) |
| Water now | Calibrated: reading below the threshold; any time: below the safety floor for an hour | Water: *Watered* or *Still moist, not watering* |
| No data | The soil sensor has no value and nothing is known yet | none |
| Air too dry, Too cold, Too hot | An air problem whose task is not checked off yet (see [Routine care and air](#routine-care-and-air)) | the air task |

When a plant has several needs, the most urgent one is its status and the others are in the
status attribute `reasons`, for example `["below_threshold", "air_too_dry"]` shows *Water now*.

A need sets the status only while its task is open. Once you check the task off, the need stays in
`reasons`, and the status shows the next need that still has an open task, or else the soil
without a task: *Water soon* for a calibrated pot that is below its threshold or will be within a
day, otherwise *OK*. The same need comes back only as a new task: for example, after you check
the soil a few hours after watering, the plant shows *Water soon*; if the reading is still below
the threshold a day after the watering, it shows *Water now* with a new task.

**Still moist.** Every soil task of a pot with a sensor (check the soil, water, water now) has a
*Still moist, not watering* button for when your finger says the soil is not dry yet. No watering is
recorded and the task goes away. It comes back once the reading has dropped another 3 percentage
points and at least a day has passed, or after three days whatever the reading (the probe may sit
apart from the roots); below the safety floor, after a day. A watering ends the wait. *Dry, watered*
on a soil check records the watering, so you do not need to press anything else. Each answer is
stored with the sensor's reading at that moment; thresholds do not use the answers yet.

*Needs attention* is on exactly while the plant has an open task (any task: watering, air,
rotating...). *Water soon* alone has no task, so it does not need attention. In the first hour
after a watering there is no soil task at all: the sensor needs a few minutes to show the rise,
and its first readings jump.

Soil Mate takes the readings as they come and does not judge the sensor: whether a sensor is stuck,
silent or out of battery is visible in Home Assistant itself. A reading that has not changed for
days counts as it is. When the sensor has no value (unknown or unavailable), the last known level
(the last hourly level, else the last reading) stands in, so the status and its tasks stay; the
status attribute `no_data_since` says since when.

Water and check tasks say the reading, the level it is compared with (learned from the pot, set
by you, or the cautious level while learning), since when the soil is dry, and for watering, how:
thoroughly until water runs out of the drainage hole, with the saucer emptied after 15 minutes.
A task is due on the day its need began, so one that waited shows as overdue.

A pot is *learning* until two watering cycles with a clear plateau were seen since the last
reset; *ready* after that. The `calendar` shows forecast waterings for the next 14 days
(configurable in the options) and today's open tasks; `tasks upcoming` counts forecast waterings
in the next 7 days.

### Fixed levels

Before calibration Soil Mate uses two fixed levels per watering style:

| Watering style | Check the soil below | Water now below (safety floor) |
|---|---|---|
| Keep slightly moist | 25 % | 15 % |
| Let the top layer dry | 20 % | 10 % |
| Let most of the soil dry | 15 % | 5 % |

The safety floor is soil that is dry in any pot. It counts only after the reading stayed below it
for an hour, so a single dropout reading (MiFlora sensors sometimes report 0–10 % once) cannot
trigger it, and it ends only 3 pp above the floor. Learned thresholds never go below it. Both
levels can be changed per plant; a manual threshold replaces the automatic one (check the soil
while learning, water once calibrated) and is never below the floor.

## Routine care and air

Besides watering, each plant can have routine tasks, set in **Reconfigure → Routine tasks**:

- **Fertilizing**: liquid (with watering, interval from the species) or sticks/granules (90 days),
  only in the species' season and not during its rest period. Each kind follows the usual label
  instructions:
  - *Liquid* goes into the watering water. When it is due within 7 days and the plant needs water,
    the watering task becomes *Water with fertilizer* with the buttons *Watered with fertilizer* and
    *Watered without fertilizer*. Dried-out soil (below the safety floor) gets plain water first;
    the fertilizer waits for moist soil. An overdue fertilizing is never held back: without a
    watering it stays its own task.
  - *Sticks or granules*: *Replace fertilizer sticks* when their life is over; the details say to
    push them into moist soil near the edge of the pot and water them in.
- **Fertilizer in soil**: an estimate of how much fertilizer is left, shown as a bar with a word on
  the plant card (*Enough*, *Running low*, *Used up*, *Unknown*, or "resting" outside the season)
  and as the `fertilizer in soil` entity (attributes: share, days left, resting, EC use). It comes
  from the last recorded fertilizing: full when given, used up over the interval (liquid) or the
  sticks' life, at half the pace in the rest period. When a soil conductivity (EC) sensor is
  assigned, EC also counts where it clearly showed the last fertilizing: the pot is compared with
  itself at the same soil moisture before the fertilizing. EC never adds a task or records an
  event, because in real pots it shows some fertilizings and misses others; with very low EC
  (below about 50 µS/cm) it is not used at all.
- **Repotting** (interval from the species, never suggested during the rest period), **rotating**,
  **cleaning leaves** and one **own task** with a name, each with its own interval (0 = off).
- The next date counts from the last time the task was done, so checking it off early or late moves
  the schedule. Upcoming dates appear in the calendar.

With an air humidity sensor (or a temperature sensor; the soil sensor's temperature is used as a
fallback) the plant also warns when the **7-day average humidity** is below the species' minimum or
when it was **too cold or too hot for a few hours** in the last day. Each problem gives the plant
one task with concrete advice, and the plant's status shows the problem (*Air too dry*, *Too cold*,
*Too hot*) until you check the task off. Checking it off means you have seen it and done what you
can: the problem stays in the status attribute `reasons`, but the task does not return and the
status follows the soil again until the problem ends and starts again. So a heated room in winter
keeps a plant orange only until you have dealt with its task once. Every plant has its own tasks,
also when several plants share one air sensor.

**Dry air without a humidifier** (the default; tick *I use a humidifier* in the plant's routine
tasks if you do): the advice is to keep the plants that need more humidity together and away from
radiators; a tray of wet pebbles helps a little. Misting is not suggested: it raises humidity for
minutes. While the air stays dry, each plant also gets a **spider mite check** every week and a
**leaf rinse** (shower or damp cloth) every two weeks; plants whose leaves must stay dry, such as
African violets, get "brush the dust off" instead. Sources and reasoning:
[docs/research/dry-air-care.md](docs/research/dry-air-care.md).

Both features have a global switch in the options and a per-plant switch.

## Plants without a sensor

A plant without a soil sensor never gets "water", only **check the soil**, on an estimate:

- the species' base drying time (from the library), longer during its rest period;
- optional pot data (**Reconfigure → Pot**): size, material, substrate and light, as coarse factors;
- the first check of a cycle comes early on purpose (half of the estimate until the pot has taught
  something), because a check that is too early costs a touch, one that is too late a dry plant.

Answer each check with the plant's buttons **Soil dry, watered** or **Soil still moist** (or the
action `soil_mate.record_check`). "Still moist" brings the next check closer; "dry" records the
watering and teaches the pot how fast it dries (one factor per pot, changing by at most 30 % per
cycle). A watering or a checked-off task without an answer starts a new cycle but teaches nothing,
because watering dates reflect habits rather than the soil. The task text says what "dry" means for
the plant's watering style. After two answered cycles the plant is *ready*.

In a backtest on six pots with their sensors hidden, the check found the soil dry more than a day
after it got there in about one cycle in five, with one or two checks per cycle.

## Anomalies and events

Each anomaly has a severity (`warning` or `critical`), can be switched off in the options (and per
plant in its routine tasks step) and is announced once per episode:

| Anomaly | When | What happens |
|---|---|---|
| Wet too long | soil barely dried for 7 / 10 / 14 days (high / medium / low sensitivity to overwatering) | status *too wet*, task to check for standing water and drainage |
| Weak watering | a watering raised moisture less than half as much as usual | reported |

The sensor itself is not judged: a silent sensor, a low battery or a moved sensor are not reported.
A sudden sustained drop of the reading still restarts the pot's calibration (attribute `last_reset`
of *Watering threshold*).

For automations: the bus events `soil_mate_anomaly` (plant and its device, anomaly, severity,
details), `soil_mate_task_due` (task type, due date, plants and their devices) and `soil_mate_event_recorded`, and the event
entity *Soil Mate Activity* (`task_due`, `anomaly`, `care_event`) that carries the same data.

## Species photos

When you set up OpenPlantbook (options), each plant shows the photo of its species from
OpenPlantbook (the status entity's picture). Without OpenPlantbook, or for a species OpenPlantbook
has no photo of, the plant shows its icon. OpenPlantbook gives no author or licence for its photos;
the status attribute `photo_source` and `get_status` name OpenPlantbook as the source.

Only the species' scientific name is sent, to OpenPlantbook with your credentials. OpenPlantbook
often keeps a plant under an earlier name (the snake plant, *Dracaena trifasciata*, is
`sansevieria trifasciata` there), so a library species without a photo under its current name is
also searched by its synonyms, such as *Sansevieria trifasciata* or *Calathea makoyana*. A species
without a photo is asked again after a month. The photo is downloaded once per species,
kept in Home Assistant's cache folder (not in backups, fetched again if it goes missing) and served
at `/soil_mate/photos/`. Turn photos off for all plants in the options, or for one plant in its
routine tasks step. Each plant also has a *Photo* image entity, disabled by default because image
entities rewrite their state every few minutes.

## Assist and AI

**Assist.** Soil Mate registers an LLM API. In *Settings → Voice assistants*, open your conversation
agent and enable **Soil Mate** next to *Assist*. Then ask, in your language:
"do the plants need anything?", "what is there to do with the plants this week?", "I watered the
fig", or, for a plant without a sensor, "the soil of the snake plant is still moist". Plants are
found by their name, by the aliases you gave their entities in HA, and by their species' common
names. Answers mention only what needs doing; if nothing does, the assistant says so briefly.
Recorded care keeps the user who spoke.

**Summary.** The sensor *Summary* always holds a short text built from the tasks: one sentence
per kind of action ("Water: Monstera."), then waterings coming up in the next three days. It needs
no AI and changes whenever the tasks do.

**AI Task (optional).** Choose an AI Task entity in the options to get:

- the summary **reworded** in natural language, if you also turn on *Let AI reword the summary*
  (daily at a time you choose, or with the action `soil_mate.generate_summary`). The model rewords
  each sentence separately; a sentence that names other plants than its line is not used, and the
  plain text stays;
- **profiles for species outside the library** (action `soil_mate.generate_profile`). Every value is
  checked by the same rules as any profile, values contradicting OpenPlantbook are left out, and the
  profile is used only after you accept it in the plant's *Care profile* step.

## Cards

Soil Mate brings four dashboard cards. They are loaded by the integration (no resource to add) and
appear in the card picker as *Soil Mate: …*; each has a settings form. Put them where you like.

| Card | Shows | Settings |
|---|---|---|
| `custom:soil-mate-tasks-card` | What to do for the plants, most urgent first, with buttons | title, plants, short reason on/off, most tasks shown |
| `custom:soil-mate-upcoming-card` | Care coming up, grouped by day (no buttons) | title, plants, days ahead (1-14, default 7) |
| `custom:soil-mate-plants-card` | A tile per plant: photo, status, soil moisture with the threshold, next watering | title, plants, columns, photo on/off, what a click does |
| `custom:soil-mate-plant-card` | One plant: photo, species, status, bars for soil moisture, air (with the species' range) and fertilizer in soil, last care, its tasks | plant (required: the plant's device, or any entity of the plant), full or compact, bars, facts, tasks, photo, species |

Each task shows a short action, the plant, one short reason and buttons named by what
they record: *Watered*, *Fertilized*, *Done*; a soil check takes *Dry, watered* / *Still moist, not
watering*, and a watering also *Still moist, not watering*. The full explanation is behind the *Details* button. Nothing is hidden behind
gestures. The same buttons appear on notifications and are understood by Assist.

Clicking a plant on the plants card does what its *Click on a plant* setting says:

- *Show the details below the tile* (`on_click: expand`, new cards): the plant card's content
  opens below the tile's row, with the plant's tasks and their buttons. Click the tile again or the
  arrow to close it. It needs no dialog, so it also works inside pop-ups (for example Bubble Card's).
- *Open Home Assistant's dialog* (`on_click: more_info`, also when the setting is missing, so cards
  from 0.9 and earlier keep working as before): the status entity's dialog.

Task texts use the language of task texts (below); the cards' own words follow your profile's
language. Example layout: [docs/dashboard.md](docs/dashboard.md).

The plant card's `plant` can also be any entity of the plant, for example `this.entity_id` from
auto-entities, so a card for every plant can be generated (example in the dashboard doc).

### Tasks on other dashboards

Each plant's *Needs attention* entity is on exactly while the plant has an open task. Its
attributes list those tasks in the task language, with the same buttons as the cards:

- `task_count`, and `tasks`: a list of `key`, `type`, `action`, `why` and `buttons` (`action`,
  `label`).
- For cards that cannot read a list or use templates (Bubble Card, auto-entities): `task_1_action`,
  `task_1_why`, `task_1_button_1` to `task_1_button_3`, and the same for tasks 2 and 3 (empty when
  there is none).

The action `soil_mate.press_task_button` presses such a button and records the person who pressed
it, like a card does. Its fields are:

- `plant`: the plant's device or any of its entities;
- `task`: 1 = the most urgent, as in the attributes;
- `button`: 1, 2 or 3;
- optional `task_type`: refuse if the task has meanwhile become another kind;
- `task_key`: instead of plant and task.

It works for users without admin rights. For example, the first button of the first task gives
*Watered with fertilizer* for a *Water with fertilizer* task, *Dry, watered* for a soil check and *Done*
for dry air. The device's *Mark watered* button always records a plain watering.

## Tasks

Tasks are shown on the cards, in notifications and by Assist. Task texts use Home Assistant's
language by default. Because tasks are shared by everyone, you can choose the language of task texts
in the integration options (English or Polish) when people in the household read another language
than the one HA runs in. Soil Mate does not use Home Assistant's areas: texts and cards name the
plant only (area names are written in one language, which need not be the language of task texts).
A plant's device has whatever area you give it in Home Assistant.

- A task's button (*Watered*, *Dry, watered*, ...) completes that occurrence. Watering, fertilizing and
  similar tasks also record the care event, with the person who tapped. A task never comes back for
  the same occurrence, also after a restart.
- A needed task stays until it is done or no longer needed: there is no snoozing.

### Moving from the to-do list (before 0.8)

Up to 0.7 the tasks were also a to-do list, `todo.soil_mate_plant_tasks`. Version 0.8 removes it,
together with `soil_mate.snooze_task` and "deleting an item snoozes it", and deletes your own items
on that list. Automations that read the list should call `soil_mate.get_status` instead and use its
`tasks`, which come with their texts and ready notification buttons (`actions`). As a trigger, use
the *Tasks today* sensor or the `soil_mate_task_due` event.

```yaml
triggers:
  - trigger: event
    event_type: soil_mate_task_due
actions:
  - action: soil_mate.get_status
    response_variable: status
  - repeat:
      for_each: "{{ status.tasks | selectattr('key', 'eq', trigger.event.data.task_key) | list }}"
      sequence:
        - action: notify.mobile_app_phone
          data:
            title: "{{ repeat.item.summary }}"
            message: "{{ repeat.item.why }}"
            data:
              actions: "{{ repeat.item.actions }}"
```

## Notifications and blueprints

Soil Mate does not send notifications itself; it exposes events, entities and actions, and the
logic of when to notify lives in your automations. Four blueprints are small examples of using
them; copy and change them as you like:

| Blueprint | Uses | Does |
|---|---|---|
| [New task](blueprints/automation/soil_mate/new_task_notification.yaml) | `soil_mate_task_due` event, `get_status` | a push for each new task with its buttons; optionally only some plants, only urgent tasks, only when someone is home, quiet hours |
| [Today's tasks](blueprints/automation/soil_mate/daily_task_list.yaml) | `get_status` | at a set time, one push with today's tasks and their buttons |
| [Anomaly](blueprints/automation/soil_mate/anomaly_notification.yaml) | `soil_mate_anomaly` event | the anomaly's title and message to phones or to your own script (all anomalies or only critical ones, with the phones as `targets`); optional quiet hours for warnings |
| [Plant actions](blueprints/automation/soil_mate/plant_actions.yaml) | *Needs attention* entity, `soil_mate_event_recorded` event | your own actions when a plant starts or stops needing attention, or when care is recorded |

The buttons on a push are named by their effect like on the cards: *Watered*, *Fertilized*,
*Dry, watered* / *Still moist, not watering* and so on. Texts and labels
follow the language of task texts. Soil Mate handles the buttons itself, so the care is recorded
with the person who tapped.

Import a blueprint with *Settings → Automations & scenes → Blueprints → Import blueprint* and the
file's GitHub URL. The blueprint of 0.7 (`plant_care_notifications.yaml`) is no longer in the
repository; an imported copy keeps working.

## Actions

`soil_mate.record_event`, `update_event`, `delete_event`, `record_check` (answer
to a soil check), `press_task_button` (a task's button from any dashboard or script, see *Tasks on
other dashboards*), `get_status` (all plants or one, for scripts and dashboards), `generate_summary`
and `generate_profile` (with an AI Task entity). Where an action asks for a plant, any entity of
the plant works as well as its device.

`get_status` also returns `tasks`: each task's text and description in the task language, since
when it is needed, its severity, the plants, and ready notification buttons (`actions`). Use these in your own automations instead of building button ids
yourself. To find Soil Mate's entities in templates, prefer `integration_entities('soil_mate')` or
the plant's device over fixed entity ids, which keep their old name when you rename a plant.

### Entity IDs

Home Assistant names an entity once, when it is created, from the device's area, the device name
and the entity's name; it never changes it later. Plants added before 0.14 (when Soil Mate did not
ask for an area) can therefore have mixed IDs. Examples: some with the area and some without, if
the area was set after the plant was added; or the old plant name in older entities after a rename.
Soil Mate leaves existing IDs alone, because changing them breaks automations and dashboards that
use them.

To make one plant consistent, open its device page and rename each entity's ID by hand (the
entity's settings), then update the automations, scripts and dashboards that use the old IDs.
Automations that find a plant's entities by its device keep working.

## Species profiles

The built-in library covers 41 common houseplants, searchable by Latin, English and Polish names
and by earlier scientific names.
Profiles are qualitative and species-level (watering style, sensitivity to overwatering, air
humidity and temperature, rest period, fertilizing, repotting, and a base drying time used for
plants without a sensor). They are written in our own words
from horticultural sources (botanical gardens and university extension services), each field with
its sources or a note when it is an assumption. Every value shows where it came from:
`library`, `openplantbook`, `ai`, `user` or `default`.

Optional OpenPlantbook credentials (options) are used for temperature ranges of species outside
the library and for species photos.

## Troubleshooting

Download the diagnostics from the integration's page (secrets, user ids and notes are removed): it
shows what Soil Mate learned about each pot (history hours, cycles, wet anchor, threshold,
forecast) and its settings. Please attach it to issues.

## Development

See [CLAUDE.md](CLAUDE.md) for commands and [docs/](docs/) for architecture and decisions.

## License

Code: MIT. Species library data (`custom_components/soil_mate/library/`): CC BY 4.0.
Taxonomic names via [GBIF](https://www.gbif.org) (GBIF Backbone Taxonomy, CC BY 4.0).
See [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
