"""Routine care on a calendar: repotting, rotating, cleaning leaves, custom tasks and fertilizing.

Brief 6.5 and 6.7. Each routine has an interval; the next date counts from the last time it was
done (the care event), so doing it early or late moves the schedule, while snoozing a task moves only
that one occurrence (it is a task state, not an event). Fertilizing happens only in its season and,
when the species rests, not during the rest period (6.9). A routine never done before is first due
one interval after the plant was added, so a new plant does not start with a pile of tasks.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from enum import StrEnum
from typing import Final

from .tasks import Severity, TaskCandidate, TaskType, task_key

MAX_SHIFT_MONTHS: Final = 12


class FertilizingMode(StrEnum):
    OFF = "off"
    LIQUID = "liquid"  # given with water, interval from the species profile
    LONG_ACTING = "long_acting"  # sticks or granules, replaced after a longer interval


LONG_ACTING_DAYS: Final = 90  # typical life of fertilizer sticks


@dataclass(frozen=True, slots=True)
class Routine:
    """One recurring task of a plant."""

    routine_id: str  # "repot", "rotate", "clean", "fertilize", "custom"
    task_type: TaskType
    interval_days: int
    name: str | None = None  # custom tasks
    months: frozenset[int] | None = None  # only in these months (fertilizing season)
    pause_months: frozenset[int] = frozenset()  # never due in these (rest period)


@dataclass(frozen=True, slots=True)
class RoutineDue:
    routine: Routine
    due: date
    last_done: date | None


def next_due(routine: Routine, last_done: date | None, added: date) -> date:
    """Interval after the last time (or after the plant was added), moved into allowed months."""
    due = (last_done or added) + timedelta(days=routine.interval_days)
    return _allowed(due, routine)


def _allowed(day: date, routine: Routine) -> date:
    """First day on or after ``day`` in an allowed month (season, not resting)."""
    for _ in range(MAX_SHIFT_MONTHS + 1):
        in_season = routine.months is None or day.month in routine.months
        if in_season and day.month not in routine.pause_months:
            return day
        day = (day.replace(day=1) + timedelta(days=32)).replace(day=1)
    return day  # no allowed month at all: the routine is effectively off


def schedule(
    routines: Iterable[Routine], last_done: Mapping[str, date | None], added: date
) -> list[RoutineDue]:
    return [
        RoutineDue(r, next_due(r, last_done.get(r.routine_id), added), last_done.get(r.routine_id))
        for r in routines
        if r.interval_days > 0 and _has_allowed_month(r)
    ]


def _has_allowed_month(routine: Routine) -> bool:
    months = routine.months if routine.months is not None else frozenset(range(1, 13))
    return bool(months - routine.pause_months)


def candidates(plant_id: str, scheduled: Sequence[RoutineDue], today: date) -> list[TaskCandidate]:
    """Routine tasks due today or earlier. The occurrence is the due date: once done, the next
    date (and key) changes; a snooze or check-off of this occurrence keeps it hidden."""
    return [
        TaskCandidate(
            key=task_key(plant_id, s.routine.task_type, f"{s.routine.routine_id}-{s.due}"),
            plant_id=plant_id,
            task_type=s.routine.task_type,
            due=s.due,
            severity=Severity.INFO,
            reasons=(s.routine.routine_id,),
            # For the short "why": how often, and whether only in season (D-078).
            details=(
                ("interval", float(s.routine.interval_days)),
                ("seasonal", 1.0 if s.routine.months is not None else 0.0),
            ),
        )
        for s in scheduled
        if s.due <= today
    ]


def plant_routines(
    *,
    fertilizing_mode: FertilizingMode,
    fertilizing_days: int | None,
    fertilizing_months: Iterable[int],
    rest_months: Iterable[int],
    no_fertilizing_in_rest: bool,
    repot_months: int | None,
    rotate_days: int | None,
    clean_days: int | None,
    custom_name: str | None = None,
    custom_days: int | None = None,
    pause_in_rest: bool = False,
) -> list[Routine]:
    """The routines of a plant from its profile and per-plant settings (0 or None = off)."""
    rest = frozenset(rest_months)
    pause = rest if pause_in_rest else frozenset()
    routines: list[Routine] = []
    if fertilizing_mode is not FertilizingMode.OFF:
        days = fertilizing_days or (
            LONG_ACTING_DAYS if fertilizing_mode is FertilizingMode.LONG_ACTING else 30
        )
        routines.append(
            Routine(
                "fertilize",
                TaskType.FERTILIZE,
                days,
                months=frozenset(fertilizing_months),
                pause_months=rest if no_fertilizing_in_rest else frozenset(),
            )
        )
    if repot_months:
        # Repotting is done in spring; never suggest it during the rest period.
        routines.append(Routine("repot", TaskType.REPOT, repot_months * 30, pause_months=rest))
    if rotate_days:
        routines.append(Routine("rotate", TaskType.ROTATE, rotate_days, pause_months=pause))
    if clean_days:
        routines.append(Routine("clean", TaskType.CLEAN, clean_days, pause_months=pause))
    if custom_name and custom_days:
        routines.append(
            Routine("custom", TaskType.CUSTOM, custom_days, name=custom_name, pause_months=pause)
        )
    return routines


def last_done_dates(
    events: Iterable[tuple[str, datetime]], routines: Iterable[Routine]
) -> dict[str, date]:
    """Latest completion per routine from (routine id, time) pairs derived from care events."""
    wanted = {r.routine_id for r in routines}
    latest: dict[str, date] = {}
    for routine_id, at in events:
        if routine_id in wanted and (routine_id not in latest or at.date() > latest[routine_id]):
            latest[routine_id] = at.date()
    return latest
