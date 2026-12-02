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

For automations and other cards, every plant also has its entities: *Status* (with the species
photo as its picture), *Soil moisture*, *Watering threshold*, *Next watering*, *Days to watering*,
*Last watered* and *Last fertilized*, and the action `soil_mate.get_status` returns the same tasks
with their buttons.
