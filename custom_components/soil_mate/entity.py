"""Base entities."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import PlantCoordinator


def entry_device_info(entry_id: str) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, entry_id)},
        name="Soil Mate",
        manufacturer="Soil Mate",
        entry_type=DeviceEntryType.SERVICE,
    )


def plant_device_info(plant_id: str, name: str, species: str | None) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, plant_id)},
        name=name,
        manufacturer="Soil Mate",
        model=species or "Plant",
        entry_type=DeviceEntryType.SERVICE,
    )


class PlantEntity(CoordinatorEntity[PlantCoordinator]):
    """An entity on a plant's device."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: PlantCoordinator, key: str) -> None:
        super().__init__(coordinator)
        plant = coordinator.data.plant
        self._attr_unique_id = f"{plant.plant_id}_{key}"
        self._attr_translation_key = key
        self._attr_device_info = plant_device_info(
            plant.plant_id, plant.name, coordinator.data.profile.scientific_name
        )
