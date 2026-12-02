"""Generated tasks with stable keys, and their persisted state.

A task key identifies one occurrence of a need, for example "check the soil of plant X in the cycle
that started with watering event E". Because the key is stable, a task cannot be duplicated, and a
task checked off stays done for that occurrence, also after a restart.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from enum import IntEnum, StrEnum
from typing import Any, Final


class TaskType(StrEnum):
    """Kinds of generated tasks."""

    WATER = "water"
    CHECK_SOIL = "check_soil"
    FERTILIZE = "fertilize"
    MIST = "mist"
    CLEAN = "clean"
    REPOT = "repot"
    PRUNE = "prune"
    ROTATE = "rotate"
    CHECK_SENSOR = "check_sensor"
    CUSTOM = "custom"
    AIR = "air"  # air too dry: advice in the description
    CHECK_PESTS = "check_pests"  # spider mites while the air is dry (D-060)
    TEMPERATURE = "temperature"  # too cold or too hot


class Severity(IntEnum):
    """Ordering used for escalation; higher is more urgent."""

    INFO = 1
    WARNING = 2
    CRITICAL = 3


class TaskStatus(StrEnum):
    OPEN = "open"
    DONE = "done"


# How long state of tasks that are no longer generated is kept (restarts, flapping sensors).
STATE_RETENTION: Final = timedelta(days=60)


@dataclass(frozen=True, slots=True)
class TaskCandidate:
    """A task the current situation calls for."""

    key: str
    plant_id: str
    task_type: TaskType
    due: date
    severity: Severity
    reasons: tuple[str, ...] = ()
    # Values for the task's advice text, e.g. (("value", 34.0), ("limit", 60.0)).
    details: tuple[tuple[str, float], ...] = ()
    # Shared cause (e.g. the room's humidity sensor): tasks with the same group, type and reason
    # become one task for all plants affected (``members``, with each plant's limit).
    group: str | None = None
    started: datetime | None = None
    members: tuple[tuple[str, float], ...] = ()


@dataclass(frozen=True, slots=True)
class TaskState:
    """What the user did with a task occurrence."""

    key: str
    status: TaskStatus = TaskStatus.OPEN
    snoozed_until: date | None = None
    snoozed_severity: Severity | None = None
    completed_at: datetime | None = None
    completed_by: str | None = None
    last_seen: date | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "status": self.status.value,
            "snoozed_until": self.snoozed_until.isoformat() if self.snoozed_until else None,
            "snoozed_severity": int(self.snoozed_severity) if self.snoozed_severity else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "completed_by": self.completed_by,
            "last_seen": self.last_seen.isoformat() if self.last_seen else None,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> TaskState:
        def _date(value: Any) -> date | None:
            return date.fromisoformat(str(value)) if value else None

        return cls(
            key=str(data["key"]),
            status=TaskStatus(data.get("status", TaskStatus.OPEN)),
            snoozed_until=_date(data.get("snoozed_until")),
            snoozed_severity=Severity(data["snoozed_severity"])
            if data.get("snoozed_severity")
            else None,
            completed_at=datetime.fromisoformat(str(data["completed_at"]))
            if data.get("completed_at")
            else None,
            completed_by=data.get("completed_by"),
            last_seen=_date(data.get("last_seen")),
        )


def task_key(plant_id: str, task_type: TaskType, occurrence: str) -> str:
    """Stable key, e.g. ``plant:<id>:check_soil:<event id>``."""
    return f"plant:{plant_id}:{task_type.value}:{occurrence}"


def is_visible(candidate: TaskCandidate, state: TaskState | None, today: date) -> bool:
    """Done tasks never return; a snooze holds until its date unless the task escalated."""
    if state is None:
        return True
    if state.status is TaskStatus.DONE:
        return False
    if state.snoozed_until and today < state.snoozed_until:
        return state.snoozed_severity is not None and candidate.severity > state.snoozed_severity
    return True


# At the same severity, watering comes first, then checking the soil, then the sensor (D-068).
KIND_ORDER: Final = (TaskType.WATER, TaskType.CHECK_SOIL, TaskType.CHECK_SENSOR)


def task_order(task: TaskCandidate) -> tuple[int, int, date, str]:
    """Most urgent first; then by kind of action; then the oldest; then stable by key."""
    kind = KIND_ORDER.index(task.task_type) if task.task_type in KIND_ORDER else len(KIND_ORDER)
    return (-task.severity, kind, task.due, task.key)


def visible(
    candidates: Iterable[TaskCandidate], states: Mapping[str, TaskState], today: date
) -> list[TaskCandidate]:
    """Tasks to show, deduplicated by key, most urgent and earliest first."""
    unique: dict[str, TaskCandidate] = {}
    for candidate in candidates:
        kept = unique.get(candidate.key)
        if kept is None or candidate.severity > kept.severity:
            unique[candidate.key] = candidate
    shown = [c for c in unique.values() if is_visible(c, states.get(c.key), today)]
    return sorted(shown, key=task_order)


def complete(
    states: Mapping[str, TaskState], key: str, at: datetime, user_id: str | None
) -> dict[str, TaskState]:
    state = states.get(key) or TaskState(key)
    done = replace(
        state, status=TaskStatus.DONE, completed_at=at, completed_by=user_id, last_seen=at.date()
    )
    return {**states, key: done}


def snooze(
    states: Mapping[str, TaskState], key: str, until: date, severity: Severity
) -> dict[str, TaskState]:
    """Hide one occurrence until ``until``; it reappears earlier only if its severity rises."""
    state = states.get(key) or TaskState(key)
    return {**states, key: replace(state, snoozed_until=until, snoozed_severity=severity)}


def dismiss(
    states: Mapping[str, TaskState], key: str, today: date, severity: Severity
) -> dict[str, TaskState]:
    """Deleting a generated to-do item snoozes it to the next day (decision D-008)."""
    return snooze(states, key, today + timedelta(days=1), severity)


def touch_and_prune(
    states: Mapping[str, TaskState], candidates: Iterable[TaskCandidate], today: date
) -> dict[str, TaskState]:
    """Mark states of current candidates as seen today and forget long-unseen ones."""
    current = {c.key for c in candidates}
    result: dict[str, TaskState] = {}
    for key, state in states.items():
        if key in current:
            result[key] = replace(state, last_seen=today)
        elif state.last_seen is not None and today - state.last_seen <= STATE_RETENTION:
            result[key] = state
    return result


def merge_groups(candidates: Iterable[TaskCandidate]) -> list[TaskCandidate]:
    """One task per shared cause: e.g. dry air in a room is one task listing every plant.

    The key carries the group, the reason and the earliest start, so the task stays the same while
    the problem lasts; its state is kept with the first plant of the group.
    """
    plain: list[TaskCandidate] = []
    grouped: dict[tuple[str, TaskType, str], list[TaskCandidate]] = {}
    for candidate in candidates:
        if candidate.group is None:
            plain.append(candidate)
            continue
        # All reasons: plants with different advice (e.g. with and without a humidifier) get
        # their own room task; a single reason keeps the key of earlier versions.
        reason = "+".join(candidate.reasons)
        grouped.setdefault((candidate.group, candidate.task_type, reason), []).append(candidate)
    for (group, task_type, reason), items in grouped.items():
        items.sort(key=lambda c: c.plant_id)
        started = min((c.started for c in items if c.started), default=None)
        stamp = started.isoformat(timespec="minutes") if started else items[0].due.isoformat()
        limits = {key: value for c in items for key, value in c.details if key == "limit"}
        members = tuple(
            (c.plant_id, dict(c.details).get("limit", limits.get("limit", 0.0))) for c in items
        )
        plain.append(
            replace(
                items[0],
                key=f"room:{task_type.value}:{group}:{reason}-{stamp}",
                due=min(c.due for c in items),
                severity=max(c.severity for c in items),
                started=started,
                members=members,
            )
        )
    return plain
