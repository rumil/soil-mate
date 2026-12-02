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
    started: datetime | None = None
    # The plant status this task stands for while it is open (a ``PlantStatus`` value), e.g.
    # "check_soil"; None for tasks that never set the status (rotating, spider mite check...).
    need: str | None = None


@dataclass(frozen=True, slots=True)
class TaskState:
    """What the user did with a task occurrence."""

    key: str
    status: TaskStatus = TaskStatus.OPEN
    completed_at: datetime | None = None
    completed_by: str | None = None
    last_seen: date | None = None

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "status": self.status.value,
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
    """A needed task stays visible until it is done; done tasks never return (D-081)."""
    return state is None or state.status is not TaskStatus.DONE


# At the same severity, watering comes first, then checking the soil (D-068).
KIND_ORDER: Final = (TaskType.WATER, TaskType.CHECK_SOIL)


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
