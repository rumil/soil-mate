# Example dashboard

A plant view built from existing cards. The entities come from Soil Mate, so the cards find every plant by
themselves through [auto-entities](https://github.com/thomasloven/lovelace-auto-entities). The
plant tiles use [Mushroom](https://github.com/piitaya/lovelace-mushroom). The task list and the
calendar are the built-in cards. Entity IDs below are examples; yours may carry the room's name.

```yaml
type: sections
sections:
  - type: grid
    cards:
      - type: heading
        heading: Plants
      # One tile per plant, coloured by its status, sorted with plants needing attention first.
      - type: custom:auto-entities
        card:
          type: grid
          columns: 2
          square: false
        card_param: cards
        sort:
          method: state
        filter:
          include:
            - integration: soil_mate
              domain: sensor
              attributes:
                device_class: enum
              entity_id: "*_status"
              options:
                type: custom:mushroom-template-card
                entity: this.entity_id
                primary: "{{ device_attr(entity, 'name') }}"
                secondary: "{{ state_translated(entity) }}"
                icon: mdi:sprout
                icon_color: >-
                  {% set s = states(entity) %}
                  {{ 'red' if s in ['water_now', 'check_sensor', 'too_wet']
                     else 'orange' if s in ['check_soil', 'water_soon', 'too_cold', 'too_hot', 'air_too_dry']
                     else 'blue' if s == 'fertilize' else 'green' }}
                tap_action:
                  action: more-info
      - type: todo-list
        entity: todo.soil_mate_plant_tasks
        hide_completed: true
  - type: grid
    cards:
      - type: heading
        heading: Next days
      - type: calendar
        entities:
          - calendar.soil_mate_plant_care
        initial_view: listWeek
      # When each plant will need water (or a soil check), soonest first.
      - type: custom:auto-entities
        card:
          type: entities
        sort:
          method: state
        filter:
          include:
            - integration: soil_mate
              entity_id: "*_next_watering"
              options:
                format: relative
          exclude:
            - state: unknown
```

## Bubble Card

A [Bubble Card](https://github.com/Clooos/Bubble-Card) button per plant works well as a compact
alternative to the Mushroom tile. Point it at the plant's *Status* sensor and add the plant's *Mark
watered* button as a sub-button. For plants without a sensor, use the *Soil dry, watered* and *Soil
still moist* buttons instead.

## Notifications

Import the blueprint `blueprints/automation/soil_mate/plant_care_notifications.yaml` (see the README)
to get today's tasks on your phone, with buttons that record the care.
