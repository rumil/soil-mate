"""Mark-watered and mark-fertilized buttons."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SoilMateConfigEntry
from .coordinator import PlantCoordinator
from .core.events import EventSource, EventType
from .entity import PlantEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SoilMateConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    for plant_id, coordinator in entry.runtime_data.manager.coordinators.items():
        async_add_entities(
            [
                MarkButton(coordinator, "mark_watered", EventType.WATERING),
                MarkButton(coordinator, "mark_fertilized", EventType.FERTILIZING),
            ],
            config_subentry_id=plant_id,
        )


class MarkButton(PlantEntity, ButtonEntity):
    def __init__(self, coordinator: PlantCoordinator, key: str, event_type: EventType) -> None:
        super().__init__(coordinator, key)
        self._event_type = event_type

    async def async_press(self) -> None:
        user_id = self._context.user_id if self._context else None
        self.coordinator.manager.async_record_event(
            self.coordinator.plant_id, self._event_type, source=EventSource.BUTTON, user_id=user_id
        )
