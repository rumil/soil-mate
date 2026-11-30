"""One event entity for automations: tasks that became due, anomalies, recorded care events."""

from __future__ import annotations

from typing import Any

from homeassistant.components.event import EventEntity
from homeassistant.core import Event, HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from . import SoilMateConfigEntry
from .const import EVENT_ANOMALY, EVENT_RECORDED, EVENT_TASK_DUE
from .entity import entry_device_info

PARALLEL_UPDATES = 0

EVENT_TYPES = {EVENT_TASK_DUE: "task_due", EVENT_ANOMALY: "anomaly", EVENT_RECORDED: "care_event"}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SoilMateConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    async_add_entities([SoilMateActivity(entry.entry_id)])


class SoilMateActivity(EventEntity):
    """Fires once per due task, anomaly episode and care event (brief sections 7 and 10)."""

    _attr_has_entity_name = True
    _attr_translation_key = "activity"
    _attr_should_poll = False

    def __init__(self, entry_id: str) -> None:
        self._attr_event_types = list(EVENT_TYPES.values())
        self._attr_unique_id = f"{entry_id}_activity"
        self._attr_device_info = entry_device_info(entry_id)

    async def async_added_to_hass(self) -> None:
        for bus_event in EVENT_TYPES:
            self.async_on_remove(self.hass.bus.async_listen(bus_event, self._async_bus_event))

    @callback
    def _async_bus_event(self, event: Event[dict[str, Any]]) -> None:
        self._trigger_event(EVENT_TYPES[str(event.event_type)], dict(event.data))
        self.async_write_ha_state()
