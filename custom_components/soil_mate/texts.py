"""Task texts in the task language, shared by the cards, notifications, calendar and Assist.

Every task has a short action ("Water"), a target (the plant, D-084), at
most one short "why" ("Soil 18%, threshold 24%"), the full advice for the details layer and
buttons named by their effect ("Watered"), the same everywhere (D-070, D-078).
"""

from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING, Any, Final

from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .core.fertilizer import WITH_FERTILIZER
from .core.routines import FertilizingMode
from .core.status import soil_answers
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
    if WITH_FERTILIZER in task.reasons:
        return label(labels, "task_label", "water_with_fertilizer")
    if task.task_type is TaskType.FERTILIZE and FertilizingMode.LONG_ACTING in task.reasons:
        return label(labels, "task_label", "replace_sticks")
    return label(labels, "task_type", task.task_type.value)


def task_target(manager: SoilMateManager, task: TaskCandidate) -> str:
    """Whom the task is for: the plant's name (never a room: area names are in Home
    Assistant's language, not necessarily the task language, D-084)."""
    plant = manager.plants().get(task.plant_id)
    return plant.name if plant else task.plant_id


def task_summary(labels: dict[str, str], manager: SoilMateManager, task: TaskCandidate) -> str:
    """ "Action: plant" in the task language."""
    return f"{task_action(labels, manager, task)}: {task_target(manager, task)}"


def task_buttons(labels: dict[str, str], task: TaskCandidate) -> list[dict[str, Any]]:
    """Buttons named by their effect: action ``done``, ``fed``, ``dry`` or ``moist`` and its
    label. A soil check takes only its answers; a watering also "still moist" (D-098)."""
    answers = soil_answers(task)
    moist = {"action": "moist", "label": label(labels, "push_action", "moist"), "primary": False}
    if "dry" in answers:
        return [
            {"action": "dry", "label": label(labels, "push_action", "dry"), "primary": True},
            moist,
        ]
    return [*_done_buttons(labels, task), *([moist] if "moist" in answers else [])]


def _done_buttons(labels: dict[str, str], task: TaskCandidate) -> list[dict[str, Any]]:
    if WITH_FERTILIZER in task.reasons:  # liquid fertilizer joined the watering (D-093)
        return [
            {
                "action": "fed",
                "label": label(labels, "push_action", "watered_fed"),
                "primary": True,
            },
            {
                "action": "done",
                "label": label(labels, "push_action", "watered_plain"),
                "primary": False,
            },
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
    template = labels.get(f"component.{DOMAIN}.selector.task_why.options.{reason}")
    if not template:
        return None
    try:
        return template.format(**values)
    except KeyError, IndexError, ValueError:
        return None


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


def task_advice(
    labels: dict[str, str], task: TaskCandidate, manager: SoilMateManager | None = None
) -> str | None:
    """Short concrete advice for tasks that carry values (soil reading, air, temperature), and how
    to give fertilizer of the plant's kind (D-093)."""
    advice = _join(_advice(labels, task, manager), _answer_advice(labels, task, manager))
    if WITH_FERTILIZER in task.reasons:
        how = labels.get(f"component.{DOMAIN}.selector.task_advice.options.{WITH_FERTILIZER}")
        return f"{advice} {how}" if advice and how else advice or how
    return advice


def _join(*parts: str | None) -> str | None:
    return " ".join(p for p in parts if p) or None


def _answer_advice(
    labels: dict[str, str], task: TaskCandidate, manager: SoilMateManager | None
) -> str | None:
    """What "dry" means for the plant and which button to press after the check (D-098)."""
    answers = soil_answers(task)
    if not answers:
        return None
    if "dry" in answers:
        style = _style(task, manager)
        if style is None:
            return None
        option = f"check_{style}"
    else:
        option = "water"
    template = labels.get(f"component.{DOMAIN}.selector.task_answer.options.{option}")
    if not template:
        return None
    return template.format(
        dry=label(labels, "push_action", "dry"), moist=label(labels, "push_action", "moist")
    )


def _style(task: TaskCandidate, manager: SoilMateManager | None) -> str | None:
    """The plant's watering style: carried by an estimated check, else from its profile."""
    if task.reasons[:1] == ("estimated_check",) and len(task.reasons) > 1:
        return task.reasons[1]
    plant = manager.plants().get(task.plant_id) if manager is not None else None
    return manager.profile(plant).watering_style.value if manager and plant else None


def _advice(
    labels: dict[str, str], task: TaskCandidate, manager: SoilMateManager | None
) -> str | None:
    if task.reasons and task.reasons[0] == "estimated_check":
        return labels.get(f"component.{DOMAIN}.selector.task_advice.options.estimated_check")
    if not task.details or not task.reasons:
        return None
    prefix = f"component.{DOMAIN}.selector.task_advice.options."
    template = None
    if len(task.reasons) > 1:  # e.g. below_threshold + learned/manual
        template = labels.get(f"{prefix}{task.reasons[0]}_{task.reasons[1]}")
    template = template or labels.get(f"{prefix}{task.reasons[0]}")
    if not template:
        return None
    values = {key: f"{value:.0f}" for key, value in task.details}
    if task.started is not None:
        language = manager.task_language if manager is not None else "en"
        values["since"] = since_text(task.started, language)
    try:
        return template.format(**values)
    except KeyError, IndexError, ValueError:
        return None


def since_text(moment: datetime, language: str) -> str:
    """A short local time for task texts: "30.11, 11:24" (Polish) or "Nov 30, 11:24"."""
    local = dt_util.as_local(moment)
    if language.split("-", maxsplit=1)[0] == "pl":
        return local.strftime("%d.%m, %H:%M")
    return f"{MONTHS_EN[local.month - 1]} {local.day}, {local:%H:%M}"


MONTHS_EN = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
