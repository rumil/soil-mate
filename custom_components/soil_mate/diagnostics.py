"""Diagnostics with secrets redacted."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from . import SoilMateConfigEntry
from .const import CONF_OPB_CLIENT_ID, CONF_OPB_CLIENT_SECRET

TO_REDACT = {CONF_OPB_CLIENT_ID, CONF_OPB_CLIENT_SECRET, "user_id", "completed_by", "note"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: SoilMateConfigEntry
) -> dict[str, Any]:
    manager = entry.runtime_data.manager
    plants: dict[str, Any] = {}
    for plant_id, coordinator in manager.coordinators.items():
        snap = coordinator.data
        plants[plant_id] = {
            "config": dict(entry.subentries[plant_id].data),
            "profile": snap.profile.as_dict(),
            "status": snap.result.status.value,
            "reasons": list(snap.result.reasons),
            "learning": snap.result.learning.value,
            "moisture": snap.moisture,
            "events": [e.as_dict() for e in manager.events(plant_id)],
            "tasks": {k: v.as_dict() for k, v in manager.task_states(plant_id).items()},
        }
    data = {
        "options": dict(entry.options),
        "library_species": len(manager.library),
        "plants": plants,
        "assignments": [a.as_dict() for a in manager.store.assignments],
        "user_items": len(manager.store.user_items),
        "knowledge_cache": sorted(manager.knowledge.items),
    }
    return async_redact_data(data, TO_REDACT)
