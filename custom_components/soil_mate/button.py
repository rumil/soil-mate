"""Mark-watered and mark-fertilized buttons; soil check answers for plants without a sensor."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SoilMateConfigEntry
from .coordinator import PlantCoordinator
from .core.assignments import Role
from .core.events import EventSource, EventType
from .core.manual import CheckAnswer
from .entity import PlantEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SoilMateConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    manager = entry.runtime_data.manager
    for plant_id, coordinator in manager.coordinators.items():
        buttons: list[ButtonEntity] = [
            MarkButton(coordinator, "mark_watered", EventType.WATERING),
            MarkButton(coordinator, "mark_fertilized", EventType.FERTILIZING),
        ]
        if Role.SOIL_MOISTURE not in manager.plant(plant_id).sensors:
            buttons += [
                CheckButton(coordinator, "soil_dry_watered", CheckAnswer.DRY),
                CheckButton(coordinator, "soil_still_moist", CheckAnswer.MOIST),
            ]
        async_add_entities(buttons, config_subentry_id=plant_id)


class MarkButton(PlantEntity, ButtonEntity):
    def __init__(self, coordinator: PlantCoordinator, key: str, event_type: EventType) -> None:
        super().__init__(coordinator, key)
        self._event_type = event_type

    async def async_press(self) -> None:
        user_id = self._context.user_id if self._context else None
        self.coordinator.manager.async_record_event(
            self.coordinator.plant_id, self._event_type, source=EventSource.BUTTON, user_id=user_id
        )


class CheckButton(PlantEntity, ButtonEntity):
    """Answer to "check the soil": dry (and watered) or still moist (D-047)."""

    def __init__(self, coordinator: PlantCoordinator, key: str, answer: CheckAnswer) -> None:
        super().__init__(coordinator, key)
        self._answer = answer

    async def async_press(self) -> None:
        user_id = self._context.user_id if self._context else None
        self.coordinator.manager.async_record_check(
            self.coordinator.plant_id, self._answer, source=EventSource.BUTTON, user_id=user_id
        )
