"""Base entities."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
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


def area_name(hass: HomeAssistant, area_id: str | None) -> str | None:
    """The name of an area (``suggested_area`` takes a name), None when it is gone."""
    area = ar.async_get(hass).async_get_area(area_id) if area_id else None
    return area.name if area else None


def plant_device_info(
    plant_id: str, name: str, species: str | None, area: str | None = None
) -> DeviceInfo:
    """``area`` (a name) is applied only when Home Assistant creates the device, so the entity
    ids of a new plant get it from the start, like any new device's (D-097)."""
    return DeviceInfo(
        identifiers={(DOMAIN, plant_id)},
        name=name,
        manufacturer="Soil Mate",
        model=species or "Plant",
        entry_type=DeviceEntryType.SERVICE,
        suggested_area=area,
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
            plant.plant_id,
            plant.name,
            coordinator.data.profile.scientific_name,
            area_name(coordinator.hass, plant.device_area),
        )
