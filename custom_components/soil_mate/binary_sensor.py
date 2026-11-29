"""Needs-attention binary sensor per plant."""

from __future__ import annotations

from homeassistant.components.binary_sensor import BinarySensorDeviceClass, BinarySensorEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SoilMateConfigEntry
from .coordinator import PlantCoordinator
from .entity import PlantEntity

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SoilMateConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    for plant_id, coordinator in entry.runtime_data.manager.coordinators.items():
        async_add_entities([NeedsAttention(coordinator)], config_subentry_id=plant_id)


class NeedsAttention(PlantEntity, BinarySensorEntity):
    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    def __init__(self, coordinator: PlantCoordinator) -> None:
        super().__init__(coordinator, "needs_attention")

    @property
    def is_on(self) -> bool:
        return self.coordinator.data.result.needs_attention
