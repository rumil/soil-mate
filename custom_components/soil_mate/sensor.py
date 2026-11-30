"""Plant status and history sensors, plus the global task counter."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from . import SoilMateConfigEntry
from .coordinator import PlantCoordinator, PlantSnapshot
from .core.events import CareEvent
from .core.status import CYCLES_NEEDED, LearningStage, PlantStatus
from .entity import PlantEntity, entry_device_info
from .manager import SoilMateManager

PARALLEL_UPDATES = 0


@dataclass(frozen=True, kw_only=True)
class PlantSensorDescription(SensorEntityDescription):
    value: Callable[[PlantSnapshot], Any]
    attributes: Callable[[PlantSnapshot], dict[str, Any]] = lambda _: {}
    event: Callable[[PlantSnapshot], CareEvent | None] | None = None


def _event_attrs(event: CareEvent | None) -> dict[str, Any]:
    if event is None:
        return {}
    return {
        "source": event.source.value,
        "confirmed": event.confirmed,
        "user_id": event.user_id,
        "note": event.note,
    }


PLANT_SENSORS: tuple[PlantSensorDescription, ...] = (
    PlantSensorDescription(
        key="status",
        device_class=SensorDeviceClass.ENUM,
        options=[s.value for s in PlantStatus],
        value=lambda s: s.result.status.value,
        attributes=lambda s: {
            "reasons": list(s.result.reasons),
            "check_soil_below": s.result.check_soil_below,
            "water_now_below": s.result.water_now_below,
            "species": s.profile.scientific_name,
            "profile_verified": s.profile.verified,
        },
    ),
    PlantSensorDescription(
        key="last_watered",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=lambda s: s.last_watering.at if s.last_watering else None,
        event=lambda s: s.last_watering,
    ),
    PlantSensorDescription(
        key="last_fertilized",
        device_class=SensorDeviceClass.TIMESTAMP,
        value=lambda s: s.last_fertilizing.at if s.last_fertilizing else None,
        event=lambda s: s.last_fertilizing,
    ),
    PlantSensorDescription(
        key="learning_status",
        device_class=SensorDeviceClass.ENUM,
        options=[s.value for s in LearningStage],
        entity_category=EntityCategory.DIAGNOSTIC,
        value=lambda s: s.result.learning.value,
        attributes=lambda s: {"cycles": s.result.cycles, "cycles_needed": CYCLES_NEEDED},
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SoilMateConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    manager = entry.runtime_data.manager
    for plant_id, coordinator in manager.coordinators.items():
        async_add_entities(
            [PlantSensor(coordinator, d) for d in PLANT_SENSORS], config_subentry_id=plant_id
        )
    async_add_entities([TasksTodaySensor(entry.entry_id, manager)])


class PlantSensor(PlantEntity, SensorEntity):
    entity_description: PlantSensorDescription
    # Reasons change with the status; the event details change with every event.
    _unrecorded_attributes = frozenset({"reasons", "note", "user_id"})

    def __init__(self, coordinator: PlantCoordinator, description: PlantSensorDescription) -> None:
        super().__init__(coordinator, description.key)
        self.entity_description = description
        self._user_name: str | None = None

    @property
    def native_value(self) -> Any:
        return self.entity_description.value(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        snapshot = self.coordinator.data
        attrs = self.entity_description.attributes(snapshot)
        if self.entity_description.event is not None:
            attrs |= _event_attrs(self.entity_description.event(snapshot))
            attrs["by"] = self._user_name
        return attrs

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        await self._async_resolve_user()

    @callback
    def _handle_coordinator_update(self) -> None:
        self.hass.async_create_task(self._async_resolve_user_and_write(), eager_start=True)

    async def _async_resolve_user(self) -> None:
        if self.entity_description.event is None:
            return
        event = self.entity_description.event(self.coordinator.data)
        self._user_name = await self.coordinator.manager.async_user_name(
            event.user_id if event else None
        )

    async def _async_resolve_user_and_write(self) -> None:
        await self._async_resolve_user()
        self.async_write_ha_state()


class TasksTodaySensor(SensorEntity):
    """Number of tasks due today or earlier."""

    _attr_has_entity_name = True
    _attr_translation_key = "tasks_today"
    _attr_should_poll = False

    def __init__(self, entry_id: str, manager: SoilMateManager) -> None:
        self._manager = manager
        self._attr_unique_id = f"{entry_id}_tasks_today"
        self._attr_device_info = entry_device_info(entry_id)

    @property
    def native_value(self) -> int:
        today = dt_util.now().date()
        return sum(1 for t in self._manager.visible_tasks(today) if t.due <= today)

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self._manager.async_add_task_listener(self.async_write_ha_state))
