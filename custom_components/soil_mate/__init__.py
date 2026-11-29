"""The Soil Mate integration.

M0 skeleton: sets up and unloads the main config entry. Plants (subentries), entities and
services arrive in M1.
"""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

type SoilMateConfigEntry = ConfigEntry[None]


async def async_setup_entry(hass: HomeAssistant, entry: SoilMateConfigEntry) -> bool:
    """Set up Soil Mate from a config entry."""
    return True


async def async_unload_entry(hass: HomeAssistant, entry: SoilMateConfigEntry) -> bool:
    """Unload a config entry."""
    return True
