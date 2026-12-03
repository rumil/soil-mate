# Example dashboard

A plant view made of Soil Mate's own cards (D-078). They need no extra frontend plugins and find
the plants by themselves; plants chosen in the settings narrow them down. Device ids below are
examples: pick the plant in the card's settings form instead of typing it.

```yaml
type: sections
sections:
  - type: grid
    cards:
      - type: custom:soil-mate-tasks-card
      - type: custom:soil-mate-upcoming-card
        days: 7
  - type: grid
    cards:
      - type: custom:soil-mate-plants-card
        columns: 3
        # A click opens the plant's details below its row (photo, bars, last care, tasks with
        # buttons). Leave it out or use more_info for Home Assistant's dialog instead.
        on_click: expand
  - type: grid
    cards:
      # One plant in detail, like a flower card; compact keeps it small next to others.
      - type: custom:soil-mate-plant-card
        plant: 0123456789abcdef0123456789abcdef
      - type: custom:soil-mate-plant-card
        plant: fedcba9876543210fedcba9876543210
        display: compact
```

The details of an opened tile are the plant card's content and take the full width of the card, so
on a phone the plants card can stand alone (for example in a Bubble Card pop-up) and still show
each plant's tasks: there is no dialog that could open behind the pop-up or close it.

A view for some plants only: the same cards with `plants` set to their devices (chosen in the
settings form), for example on the tasks and plants cards.

## A full card for every plant (auto-entities)

The plant card takes any entity of the plant in `plant`, so auto-entities can generate one per
plant, new plants included:

```yaml
type: custom:auto-entities
card:
  type: grid
  columns: 2
  square: false
card_param: cards
filter:
  include:
    - integration: soil_mate
      entity_id: "sensor.*_status"
      options:
        type: custom:soil-mate-plant-card
        plant: this.entity_id
        display: full
sort:
  method: name
```

## Tasks on another dashboard (Bubble Card)

A plant's *Needs attention* entity is on exactly while it has an open task, and its attributes
hold the tasks and their button labels (`task_1_action`, `task_1_button_1` to `task_1_button_3`,
...). The action `soil_mate.press_task_button` presses a button and records who pressed it. So a
"Now" section needs one auto-entities rule and fixed button settings, with no templates:

```yaml
type: custom:auto-entities
card:
  type: vertical-stack
card_param: cards
filter:
  include:
    - integration: soil_mate
      entity_id: "binary_sensor.*_needs_attention"
      state: "on"
      options:
        type: custom:bubble-card
        card_type: button
        button_type: state
        entity: this.entity_id
        show_attribute: true
        attribute: task_1_action
        sub_button:
          - show_attribute: true
            attribute: task_1_button_1
            tap_action:
              action: perform-action
              perform_action: soil_mate.press_task_button
              data:
                plant: this.entity_id
                task: 1
                button: 1
          - show_attribute: true
            attribute: task_1_button_2
            tap_action:
              action: perform-action
              perform_action: soil_mate.press_task_button
              data:
                plant: this.entity_id
                task: 1
                button: 2
```

The Bubble Card options above are an example; check them against your Bubble Card version (for
example how it hides a sub-button whose attribute is empty, for tasks with one button). Add
`task_type` to the data if you want a press refused when the task has changed since the dashboard
was drawn.

## Entities

For automations and other cards, every plant also has its entities: *Status* (with the species
photo as its picture), *Soil moisture*, *Watering threshold*, *Next watering*, *Days to watering*,
*Last watered*, *Last fertilized*, *Fertilizer in soil* and *Needs attention* (with its open tasks),
and the action `soil_mate.get_status` returns the same tasks with their buttons.
