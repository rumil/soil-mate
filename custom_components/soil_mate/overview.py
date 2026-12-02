"""What needs doing, in words: shared by the Assist tools, the AI summary and scripts.

Built only from computed, deterministic data (status, tasks, forecasts, routines). Texts come from
the integration's translations in the requested language, so an assistant only has to read them
out; it must not add anything (brief 9.1, 9.2).
"""

from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.translation import async_get_translations
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .core.status import PlantStatus
from .knowledge.library import fold
from .manager import SoilMateManager
from .texts import task_advice

# Statuses that need action even without a task (the soil is still above the threshold).
STATUS_ACTIONS = (PlantStatus.WATER_SOON, PlantStatus.TOO_WET)


async def async_labels(hass: HomeAssistant, language: str) -> dict[str, str]:
    labels: dict[str, str] = {}
    for category in ("selector", "entity"):
        labels |= await async_get_translations(hass, language, category, [DOMAIN])
    return labels


def _label(labels: dict[str, str], key: str, fallback: str) -> str:
    return labels.get(f"component.{DOMAIN}.{key}", fallback)


def plant_room(hass: HomeAssistant, manager: SoilMateManager, plant_id: str) -> str | None:
    device = dr.async_get(hass).async_get_device_by_identifier(
        (DOMAIN, plant_id), manager.entry.entry_id
    )
    if device and device.area_id and (area := ar.async_get(hass).async_get_area(device.area_id)):
        return area.name
    return None


def plant_names(hass: HomeAssistant, manager: SoilMateManager, plant_id: str) -> set[str]:
    """Every name a person may use for the plant: its name, HA aliases, species names."""
    plant = manager.plant(plant_id)
    names = {plant.name}
    registry = dr.async_get(hass)
    device = registry.async_get_device_by_identifier((DOMAIN, plant_id), manager.entry.entry_id)
    if device and device.name_by_user:
        names.add(device.name_by_user)
    if device:
        for entry in er.async_entries_for_device(er.async_get(hass), device.id):
            names.update(a for a in entry.aliases if isinstance(a, str))
    entry_lib = manager.library.get(plant.species_id) if plant.species_id else None
    if entry_lib:
        names.add(entry_lib.scientific_name)
        names.update(n for ns in entry_lib.names.values() for n in ns)
    elif plant.scientific_name:
        names.add(plant.scientific_name)
    return names


def match_plants(hass: HomeAssistant, manager: SoilMateManager, query: str) -> list[str]:
    """Plants whose name, alias or species matches ``query`` (exact first, then partial)."""
    wanted = fold(query)
    plants = [p for p, cfg in manager.plants().items() if not cfg.archived]
    names = {p: {fold(n) for n in plant_names(hass, manager, p)} for p in plants}
    exact = [p for p in plants if wanted in names[p]]
    if exact:
        return exact
    return [p for p in plants if any(wanted in n or n in wanted for n in names[p] if len(n) > 2)]


SOIL_REASONS = {
    (reason,)
    for reason in (
        "below_safety_floor",
        "below_threshold",
        "below_fallback_level",
        "low_after_watering",
    )
}


def overview(  # noqa: PLR0912 (one loop that gathers several kinds of items)
    hass: HomeAssistant,
    manager: SoilMateManager,
    labels: dict[str, str],
    *,
    only: list[str] | None = None,
    days: int = 0,
) -> dict[str, Any]:
    """Per plant: status, what to do now (and, with ``days``, what comes up), in words."""
    today = dt_util.now().date()
    horizon = today + timedelta(days=days)
    tasks = manager.visible_tasks()
    plants: list[dict[str, Any]] = []
    needing: list[str] = []
    for plant_id, coordinator in manager.coordinators.items():
        snap = coordinator.data
        if snap is None or snap.plant.archived or (only is not None and plant_id not in only):
            continue
        actions: list[str] = []
        for task in tasks:
            members = {m for m, _ in task.members} or {task.plant_id}
            if plant_id not in members or task.due > today:
                continue
            label = _label(labels, f"selector.task_type.options.{task.task_type.value}", "")
            if task.task_type.value == "custom" and snap.plant.custom_name:
                label = snap.plant.custom_name
            # Soil tasks stay short for Assist: the reading is in ``soil_moisture_pct``.
            advice = (
                None if task.reasons[:1] in SOIL_REASONS else task_advice(labels, task, manager)
            )
            actions.append(f"{label}: {advice}" if advice else label)
        status = snap.result.status
        if status in STATUS_ACTIONS:
            actions.append(_label(labels, f"entity.sensor.status.state.{status.value}", status))
        upcoming: list[dict[str, str]] = []
        if days:
            forecast = snap.result.forecast
            if forecast is not None:
                day = dt_util.as_local(forecast.due).date()
                if today < day <= horizon:
                    target = snap.pot.forecast_target.value if snap.pot.forecast_target else "water"
                    upcoming.append(_upcoming(labels, target, day, forecast.confidence.value))
            for item in snap.scheduled:
                if today < item.due <= horizon:
                    upcoming.append(_upcoming(labels, item.routine.task_type.value, item.due, None))
        entry: dict[str, Any] = {
            "name": snap.plant.name,
            "species": snap.profile.scientific_name,
            "room": plant_room(hass, manager, plant_id),
            "status": _label(labels, f"entity.sensor.status.state.{status.value}", status),
            "actions": actions,
            "soil_moisture_pct": round(snap.moisture) if snap.moisture is not None else None,
        }
        if days:
            entry["upcoming"] = sorted(upcoming, key=lambda u: u["date"])
        plants.append(entry)
        if actions:
            needing.append(snap.plant.name)
    return {
        "checked_at": dt_util.now().strftime("%Y-%m-%d %H:%M"),
        "plants_needing_action": needing,
        "plants": plants,
    }


def _upcoming(
    labels: dict[str, str], task_type: str, day: date, confidence: str | None
) -> dict[str, str]:
    item = {
        "task": _label(labels, f"selector.task_type.options.{task_type}", task_type),
        "date": day.isoformat(),
    }
    if confidence:
        item["confidence"] = _label(
            labels, f"selector.calendar_text.options.{confidence}", confidence
        )
    return item
