"""Shared fixtures for Home Assistant layer tests."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from unittest.mock import patch

import pytest
from homeassistant.config_entries import ConfigSubentryData
from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from pytest_homeassistant.common import MockConfigEntry

from custom_components.soil_mate.const import (
    CONF_ARCHIVED,
    CONF_AREA_ID,
    CONF_EXTERNAL_ACCEPTED,
    CONF_MANUAL_THRESHOLD,
    CONF_OVERRIDES,
    CONF_SCIENTIFIC_NAME,
    CONF_SENSORS,
    CONF_SPECIES_ID,
    DOMAIN,
    SUBENTRY_PLANT,
)


@pytest.fixture(autouse=True)
def no_photo_requests(request: pytest.FixtureRequest) -> Any:
    """Tests never look up photos on OpenPlantbook unless marked ``photo_requests`` (mocked there)."""
    if request.node.get_closest_marker("photo_requests"):
        yield
        return
    with patch("custom_components.soil_mate.photos.PlantPhotos.async_fetch", return_value=set()):
        yield


SENSOR_CLASSES = {
    "moisture": ("moisture", "%"),
    "conductivity": ("conductivity", "µS/cm"),
    "temperature": ("temperature", "°C"),
    "illuminance": ("illuminance", "lx"),
    "battery": ("battery", "%"),
}


@dataclass
class FakeSensor:
    device_id: str
    entities: dict[str, str]  # role key -> entity_id


@pytest.fixture
def make_sensor(hass: HomeAssistant) -> Callable[..., FakeSensor]:
    """Create a MiFlora-like device with registry entries and states."""

    def _make(suffix: str, area_name: str | None = None, moisture: str = "35") -> FakeSensor:
        source = MockConfigEntry(domain="xiaomi_ble", title=suffix)
        source.add_to_hass(hass)
        area_id = ar.async_get(hass).async_get_or_create(area_name).id if area_name else None
        device = dr.async_get(hass).async_get_or_create(
            config_entry_id=source.entry_id,
            identifiers={("xiaomi_ble", suffix)},
            name=f"Sensor {suffix}",
        )
        if area_id:
            dr.async_get(hass).async_update_device(device.id, area_id=area_id)
        registry = er.async_get(hass)
        entities: dict[str, str] = {}
        for key, (device_class, unit) in SENSOR_CLASSES.items():
            entry = registry.async_get_or_create(
                "sensor",
                "xiaomi_ble",
                f"{suffix}_{key}",
                config_entry=source,
                device_id=device.id,
                original_device_class=device_class,
                unit_of_measurement=unit,
                suggested_object_id=f"probe_{suffix}_{key}",
            )
            entities[key] = entry.entity_id
            value = moisture if key == "moisture" else "100"
            hass.states.async_set(
                entry.entity_id, value, {"device_class": device_class, "unit_of_measurement": unit}
            )
        return FakeSensor(device.id, entities)

    return _make


def plant_subentry(
    title: str,
    *,
    species_id: str | None = "spathiphyllum",
    scientific_name: str | None = "Spathiphyllum",
    sensors: dict[str, str] | None = None,
    archived: bool = False,
    overrides: dict[str, Any] | None = None,
    manual_threshold: float | None = None,
    subentry_id: str | None = None,
    area_id: str | None = None,
    extra: dict[str, Any] | None = None,
) -> ConfigSubentryData:
    data: dict[str, Any] = {
        CONF_SPECIES_ID: species_id,
        CONF_SCIENTIFIC_NAME: scientific_name,
        CONF_SENSORS: sensors or {},
        CONF_AREA_ID: area_id,
        CONF_ARCHIVED: archived,
        CONF_OVERRIDES: overrides or {},
        CONF_MANUAL_THRESHOLD: manual_threshold,
        CONF_EXTERNAL_ACCEPTED: False,
    } | (extra or {})
    result = ConfigSubentryData(
        data=data, subentry_type=SUBENTRY_PLANT, title=title, unique_id=None
    )
    if subentry_id:
        result["subentry_id"] = subentry_id
    return result


@pytest.fixture
def make_entry(hass: HomeAssistant) -> Callable[..., MockConfigEntry]:
    def _make(
        *subentries: ConfigSubentryData, options: dict[str, Any] | None = None
    ) -> MockConfigEntry:
        entry = MockConfigEntry(
            domain=DOMAIN,
            data={},
            options=options or {},
            subentries_data=list(subentries),
            version=1,
            minor_version=1,
        )
        entry.add_to_hass(hass)
        return entry

    return _make
