"""Config flow for Soil Mate."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult

from .const import DOMAIN


class SoilMateConfigFlow(ConfigFlow, domain=DOMAIN):
    """Create the single Soil Mate entry that holds global settings."""

    VERSION = 1
    MINOR_VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        """Confirm adding the integration."""
        if user_input is not None:
            return self.async_create_entry(title="Soil Mate", data={})
        return self.async_show_form(step_id="user")
