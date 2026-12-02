# Example dashboard

A plant view made of Soil Mate's own cards (D-078). They need no extra frontend plugins and find
the plants by themselves; areas and plants in the settings narrow them down. Device ids below are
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
  - type: grid
    cards:
      # One plant in detail, like a flower card; compact keeps it small next to others.
      - type: custom:soil-mate-plant-card
        plant: 0123456789abcdef0123456789abcdef
      - type: custom:soil-mate-plant-card
        plant: fedcba9876543210fedcba9876543210
        display: compact
```

A room view: the same cards with `area` set, for example `area: office` on the tasks and
plants cards, shows only that room's plants and tasks.

For automations and other cards, every plant also has its entities: *Status* (with the species
photo as its picture), *Soil moisture*, *Watering threshold*, *Next watering*, *Days to watering*,
*Last watered* and *Last fertilized*, and the action `soil_mate.get_status` returns the same tasks
with their buttons.
