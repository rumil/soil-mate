"""Diagnostics with secrets redacted."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.core import HomeAssistant

from . import SoilMateConfigEntry
from .const import CONF_OPB_CLIENT_ID, CONF_OPB_CLIENT_SECRET
from .coordinator import PlantCoordinator

TO_REDACT = {CONF_OPB_CLIENT_ID, CONF_OPB_CLIENT_SECRET, "user_id", "completed_by", "note"}


def _pot(coordinator: PlantCoordinator) -> dict[str, Any]:
    """What was learned about the pot (no readings, only derived values)."""
    pot = coordinator.pot
    forecast = pot.forecast
    return {
        "hours_of_history": len(coordinator.hours),
        "cycles_since_reset": pot.cycles_since_reset,
        "wet_anchor": pot.anchor,
        "learned_threshold": pot.threshold,
        "level": pot.level,
        "cycle_start": pot.cycle_start.isoformat() if pot.cycle_start else None,
        "last_reset": pot.last_reset.isoformat() if pot.last_reset else None,
        "forecast": {
            "due": forecast.due.isoformat(),
            "earliest": forecast.earliest.isoformat(),
            "latest": forecast.latest.isoformat(),
            "confidence": forecast.confidence.value,
            "method": forecast.method,
            "rate_per_day": forecast.rate_per_day,
        }
        if forecast
        else None,
    }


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
            "freshness": snap.freshness,
            "moisture_last_reported": snap.moisture_last_reported.isoformat()
            if snap.moisture_last_reported
            else None,
            "device_last_seen": snap.device_last_seen.isoformat()
            if snap.device_last_seen
            else None,
            "pot": _pot(coordinator),
            "anomalies": [{"key": a.key, "severity": a.severity.value} for a in snap.anomalies],
            "soil_checks": [
                {"at": c.at.isoformat(), "answer": c.answer.value}
                for c in manager.checks(plant_id)[-10:]
            ],
            "air": None
            if snap.air is None
            else {
                "humidity_7d": snap.air.humidity_7d,
                "problems": [p.value for p in snap.air.problems],
            },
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
