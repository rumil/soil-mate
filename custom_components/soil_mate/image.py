"""Species photo as an image entity on the plant's device (D-077).

Disabled by default: Home Assistant rotates an image entity's access token every 5 minutes and
writes its state each time, which would exceed the recorder budget of about 50 state changes per
plant a day. The status entity shows the same photo as its picture at no cost.
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from homeassistant.components.image import ImageEntity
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
    manager = entry.runtime_data.manager
    for plant_id, coordinator in manager.coordinators.items():
        if manager.photos_enabled(manager.plant(plant_id)):
            async_add_entities([PlantPhoto(hass, coordinator)], config_subentry_id=plant_id)


class PlantPhoto(PlantEntity, ImageEntity):
    _attr_entity_registry_enabled_default = False

    def __init__(self, hass: HomeAssistant, coordinator: PlantCoordinator) -> None:
        PlantEntity.__init__(self, coordinator, "photo")
        ImageEntity.__init__(self, hass)

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.data.photo is not None

    @property
    def content_type(self) -> str:
        photo = self.coordinator.data.photo
        return photo.photo.mime if photo else "image/jpeg"

    @property
    def image_last_updated(self) -> datetime | None:
        photo = self.coordinator.data.photo
        return photo.fetched if photo else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        photo = self.coordinator.data.photo
        if photo is None:
            return {}
        return {
            "author": photo.photo.author,
            "license": photo.photo.license,
            "license_url": photo.photo.license_url,
            "source": photo.photo.source_url,
        }

    async def async_image(self) -> bytes | None:
        photo = self.coordinator.data.photo
        if photo is None:
            return None
        return await self.coordinator.manager.photos.async_read(photo)
