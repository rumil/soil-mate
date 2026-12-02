"""Task texts in the task language, shared by the cards, notifications, calendar and Assist.

Every task has a short action ("Water"), a target (the plant, or the room for a room task), at
most one short "why" ("Soil 18%, threshold 24%"), the full advice for the details layer and
buttons named by their effect ("Watered"), the same everywhere (D-070, D-078).
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any, Final

from homeassistant.core import HomeAssistant
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .core.tasks import TaskCandidate, TaskType

if TYPE_CHECKING:
    from .manager import SoilMateManager

# The button of a task, named by what pressing it records (``selector.push_action``).
EFFECTS: Final = {
    TaskType.WATER: "watered",
    TaskType.FERTILIZE: "fertilized",
    TaskType.MIST: "misted",
    TaskType.CLEAN: "cleaned",
    TaskType.REPOT: "repotted",
    TaskType.PRUNE: "pruned",
    TaskType.ROTATE: "rotated",
    TaskType.CHECK_SOIL: "checked",
    TaskType.CHECK_PESTS: "checked",
    TaskType.TEMPERATURE: "checked",
    TaskType.AIR: "done",
    TaskType.CUSTOM: "done",
}


def label(labels: dict[str, str], selector: str, option: str, fallback: str | None = None) -> str:
    """A translated selector option (``selector.<selector>.options.<option>``)."""
    return labels.get(
        f"component.{DOMAIN}.selector.{selector}.options.{option}",
        option if fallback is None else fallback,
    )


def task_action(labels: dict[str, str], manager: SoilMateManager, task: TaskCandidate) -> str:
    """The short action: the task type, a custom routine's own name, or what the reason asks."""
    if task.task_type is TaskType.CUSTOM:
        plant = manager.plants().get(task.plant_id)
        if plant and plant.custom_name:
            return plant.custom_name
    if task.reasons[:1] == ("wet_too_long",):
        return label(labels, "task_label", "check_drainage")
    return label(labels, "task_type", task.task_type.value)


def task_target(manager: SoilMateManager, task: TaskCandidate) -> str:
    """Whom the task is for: the plant, or the room of a task shared by several plants."""
    if task.group and task.members:
        return place_name(manager.hass, task.group)
    plant = manager.plants().get(task.plant_id)
    return plant.name if plant else task.plant_id


def task_summary(labels: dict[str, str], manager: SoilMateManager, task: TaskCandidate) -> str:
    """ "Action: plant" (or room) in the task language."""
    return f"{task_action(labels, manager, task)}: {task_target(manager, task)}"


def task_buttons(labels: dict[str, str], task: TaskCandidate) -> list[dict[str, Any]]:
    """Buttons named by their effect: action ``done``, ``dry`` or ``moist`` and its label."""
    if "estimated_check" in task.reasons:
        return [
            {"action": "dry", "label": label(labels, "push_action", "dry"), "primary": True},
            {"action": "moist", "label": label(labels, "push_action", "moist"), "primary": False},
        ]
    effect = EFFECTS.get(task.task_type, "done")
    return [{"action": "done", "label": label(labels, "push_action", effect), "primary": True}]


def task_why(
    labels: dict[str, str], task: TaskCandidate, manager: SoilMateManager | None = None
) -> str | None:
    """One short reason for the main view; the full advice stays in the details (D-070)."""
    if not task.reasons:
        return None
    reason = task.reasons[0]
    values = {key: f"{value:.0f}" for key, value in task.details}
    language = manager.task_language if manager is not None else "en"
    details = dict(task.details)
    if days := details.get("interval"):  # a routine: how often
        values["period"] = period_text(labels, int(days), language)
        reason = "routine_season" if details.get("seasonal") else "routine"
    elif task.group and task.members and f"{reason}_room" in _why_keys(labels):
        reason = f"{reason}_room"
    template = labels.get(f"component.{DOMAIN}.selector.task_why.options.{reason}")
    if not template:
        return None
    try:
        return template.format(**values)
    except KeyError, IndexError, ValueError:
        return None


def _why_keys(labels: dict[str, str]) -> set[str]:
    prefix = f"component.{DOMAIN}.selector.task_why.options."
    return {k.removeprefix(prefix) for k in labels if k.startswith(prefix)}


def period_text(labels: dict[str, str], days: int, language: str) -> str:
    """ "tydzień", "4 tygodnie", "24 miesiące", "10 dni" (or "week", "4 weeks"...)."""
    if days >= 60:
        count, unit = round(days / 30.44), "month"
    elif days % 7 == 0:
        count, unit = days // 7, "week"
    else:
        count, unit = days, "day"
    word = label(labels, "time_unit", f"{unit}_{plural_form(count, language)}", unit)
    return word if count == 1 else f"{count} {word}"


def plural_form(count: int, language: str) -> str:
    """CLDR plural category for Polish (one, few, many) and English (one, many)."""
    if count == 1:
        return "one"
    if language.split("-", maxsplit=1)[0] == "pl" and count % 10 in (2, 3, 4):
        return "many" if count % 100 in (12, 13, 14) else "few"
    return "many"


def place_name(hass: HomeAssistant, entity_id: str) -> str:
    """The room of a sensor (its area, or its device's), else the sensor's name."""
    entry = er.async_get(hass).async_get(entity_id)
    area_id = entry.area_id if entry else None
    if entry and not area_id and entry.device_id:
        device = dr.async_get(hass).async_get(entry.device_id)
        area_id = device.area_id if device else None
    if area_id and (area := ar.async_get(hass).async_get_area(area_id)):
        return area.name
    state = hass.states.get(entity_id)
    return str(state.name) if state else entity_id


def task_advice(
    labels: dict[str, str], task: TaskCandidate, manager: SoilMateManager | None = None
) -> str | None:
    """Short concrete advice for tasks that carry values (soil reading, air, temperature)."""
    if task.reasons and task.reasons[0] == "estimated_check" and len(task.reasons) > 1:
        return labels.get(
            f"component.{DOMAIN}.selector.task_advice.options.estimated_check_{task.reasons[1]}"
        )
    if not task.details or not task.reasons:
        return None
    room = bool(task.group and task.members and manager)
    suffix = "_room" if room else ""
    prefix = f"component.{DOMAIN}.selector.task_advice.options."
    template = None
    if len(task.reasons) > 1:  # e.g. below_threshold + learned/manual
        template = labels.get(f"{prefix}{task.reasons[0]}_{task.reasons[1]}{suffix}")
    template = template or labels.get(f"{prefix}{task.reasons[0]}{suffix}")
    if not template:
        return None
    values = {key: f"{value:.0f}" for key, value in task.details}
    if task.started is not None:
        language = manager.task_language if manager is not None else "en"
        values["since"] = since_text(task.started, language)
    if room and manager is not None and task.reasons[0] in NAMES_ONLY:
        names = manager.plants()
        values["plants"] = ", ".join(
            sorted(names[m].name if m in names else m for m, _ in task.members)
        )
    elif room and manager is not None:
        unit = "%" if task.task_type is TaskType.AIR else " °C"
        names = manager.plants()
        by_limit: dict[float, list[str]] = {}
        for plant_id, limit in task.members:
            name = names[plant_id].name if plant_id in names else plant_id
            by_limit.setdefault(limit, []).append(name)
        order = sorted(by_limit, reverse=task.reasons[0] != "too_hot")
        values["plants"] = "; ".join(
            f"{', '.join(sorted(by_limit[limit]))} ({limit:.0f}{unit})" for limit in order
        )
    try:
        return template.format(**values)
    except KeyError, IndexError, ValueError:
        return None


# Room tasks that list plant names without each plant's limit (D-060).
NAMES_ONLY = frozenset({"spider_mites", "rinse_leaves", "brush_leaves"})


def since_text(moment: datetime, language: str) -> str:
    """A short local time for task texts: "30.11, 11:24" (Polish) or "Nov 30, 11:24"."""
    local = dt_util.as_local(moment)
    if language.split("-", maxsplit=1)[0] == "pl":
        return local.strftime("%d.%m, %H:%M")
    return f"{MONTHS_EN[local.month - 1]} {local.day}, {local:%H:%M}"


MONTHS_EN = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
