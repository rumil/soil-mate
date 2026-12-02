"""The plant summary: deterministic text, optionally reworded by AI line by line (D-062).

One line per kind of action ("Water: Peace lily."), then what comes up in the next days. AI may
only reword each line on its own; a reworded sentence is kept only if it names exactly the plants
and rooms of its line, so two different actions can never be merged into one sentence.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from homeassistant.core import HomeAssistant
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .core.tasks import TaskCandidate, TaskType
from .knowledge.library import fold
from .manager import SoilMateManager
from .overview import STATUS_ACTIONS
from .todo import MONTHS_EN, place_name

UPCOMING_DAYS = 3


@dataclass(frozen=True, slots=True)
class Line:
    """One sentence of the summary: a label and the plants (or rooms) it concerns."""

    label: str
    items: tuple[str, ...] = ()
    names: tuple[str, ...] = ()  # names a reworded sentence must keep
    dates: tuple[str, ...] = ()  # dates a reworded sentence must keep as written

    @property
    def text(self) -> str:
        return f"{self.label}: {', '.join(self.items)}." if self.items else f"{self.label}."


# At the same severity, watering comes first, then checking the soil, then the sensor (D-068).
KIND_ORDER = (TaskType.WATER, TaskType.CHECK_SOIL, TaskType.CHECK_SENSOR)


def task_order(task: TaskCandidate) -> tuple[int, int, date, str]:
    """Most urgent first; then by kind of action; then the oldest; then stable by key."""
    kind = KIND_ORDER.index(task.task_type) if task.task_type in KIND_ORDER else len(KIND_ORDER)
    return (-task.severity, kind, task.due, task.key)


def _label(labels: dict[str, str], key: str, fallback: str) -> str:
    return labels.get(f"component.{DOMAIN}.{key}", fallback)


def _day(day: date, language: str) -> str:
    if language.split("-", maxsplit=1)[0] == "pl":
        return f"{day.day}.{day.month:02d}"
    return f"{MONTHS_EN[day.month - 1]} {day.day}"


def summary_lines(
    hass: HomeAssistant, manager: SoilMateManager, labels: dict[str, str], language: str
) -> list[Line]:
    """Today's actions grouped by kind (most urgent first), then the next days' waterings."""
    today = dt_util.now().date()
    plants = manager.plants()
    grouped: dict[str, list[tuple[str, tuple[str, ...]]]] = {}
    busy: set[str] = set()
    tasks = sorted(manager.visible_tasks(), key=task_order)
    for task in tasks:
        if task.due > today:
            continue
        label = _label(labels, f"selector.task_type.options.{task.task_type.value}", "")
        own = plants.get(task.plant_id)
        if task.task_type is TaskType.CUSTOM and own and own.custom_name:
            label = own.custom_name
        if task.group and task.members:
            room = place_name(hass, task.group)
            members = sorted(plants[m].name for m, _ in task.members if m in plants)
            busy.update(m for m, _ in task.members)
            entry = (f"{room} ({', '.join(members)})", (room, *members))
        else:
            name = own.name if own else task.plant_id
            busy.add(task.plant_id)
            entry = (name, (name,))
        if entry not in grouped.setdefault(label, []):
            grouped[label].append(entry)
    for plant_id, coordinator in manager.coordinators.items():
        snap = coordinator.data
        if snap is None or snap.plant.archived or plant_id in busy:
            continue
        status = snap.result.status
        if status in STATUS_ACTIONS:
            label = _label(labels, f"entity.sensor.status.state.{status.value}", status.value)
            grouped.setdefault(label, []).append((snap.plant.name, (snap.plant.name,)))
    lines = [
        Line(label, tuple(i for i, _ in entries), tuple(n for _, ns in entries for n in ns))
        for label, entries in grouped.items()
    ]
    if not lines:
        lines.append(Line(_label(labels, "selector.summary_text.options.nothing_today", "OK")))
    if (coming := _upcoming(manager, labels, language, today)) is not None:
        lines.append(coming)
    return lines


def _upcoming(
    manager: SoilMateManager, labels: dict[str, str], language: str, today: date
) -> Line | None:
    """Waterings (or soil checks) forecast for the next days."""
    upcoming: list[tuple[date, str]] = []
    horizon = today + timedelta(days=UPCOMING_DAYS)
    for coordinator in manager.coordinators.values():
        snap = coordinator.data
        if snap is None or snap.plant.archived or snap.result.forecast is None:
            continue
        day = dt_util.as_local(snap.result.forecast.due).date()
        if today < day <= horizon:
            upcoming.append((day, snap.plant.name))
    if not upcoming:
        return None
    upcoming.sort()
    return Line(
        _label(labels, "selector.summary_text.options.coming_up", "Coming up"),
        tuple(f"{name} ({_day(day, language)})" for day, name in upcoming),
        tuple(name for _, name in upcoming),
        tuple(dict.fromkeys(_day(day, language) for day, _ in upcoming)),
    )


def summary_text(lines: Sequence[Line]) -> str:
    return " ".join(line.text for line in lines)


def _stem(name: str) -> str:
    """Enough of a name to find it in inflected forms (Polish: "Monstera" -> "Monsterę")."""
    folded = fold(name)
    return folded if len(folded) <= 4 else folded[: max(4, len(folded) - 2)]


def mentions(text: str, name: str) -> bool:
    return _stem(name) in fold(text)


def checked_sentences(
    sentences: Sequence[str], lines: Sequence[Line], known_names: Sequence[str]
) -> str | None:
    """The reworded summary, or None when a sentence lost or added a plant or room, or lost a
    date. Only names and dates can be checked; the wording of the action is the model's."""
    if len(sentences) != len(lines):
        return None
    for sentence, line in zip(sentences, lines, strict=True):
        if not sentence.strip():
            return None
        own = {fold(n) for n in line.names}
        if not all(mentions(sentence, n) for n in line.names):
            return None
        if not all(day in sentence for day in line.dates):
            return None
        others = [n for n in known_names if fold(n) not in own]
        if any(mentions(sentence, n) for n in others):
            return None
    return " ".join(s.strip() for s in sentences)
