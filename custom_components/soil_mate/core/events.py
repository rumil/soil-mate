"""Care events: what was done to a plant, when, by whom, and whether it was detected or manual."""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Any, Final


class EventType(StrEnum):
    """Care actions (task taxonomy after Planta, plus rotating and custom)."""

    WATERING = "watering"
    FERTILIZING = "fertilizing"
    MISTING = "misting"
    CLEANING = "cleaning"
    REPOTTING = "repotting"
    PRUNING = "pruning"
    ROTATING = "rotating"
    CUSTOM = "custom"


class EventSource(StrEnum):
    """How an event entered the system."""

    DETECTED = "detected"
    BUTTON = "button"
    TODO = "todo"  # to-do list until 0.7; kept so older history still loads (D-081)
    SERVICE = "service"
    ASSIST = "assist"
    NOTIFICATION = "notification"
    CARD = "card"


# A manual "watered" within this window of a detected watering confirms it instead of adding one.
MERGE_WINDOW: Final = timedelta(hours=6)
MERGEABLE: Final = frozenset({EventType.WATERING, EventType.FERTILIZING})


@dataclass(frozen=True, slots=True)
class CareEvent:
    """One care event. ``at`` is timezone-aware."""

    event_id: str
    event_type: EventType
    at: datetime
    source: EventSource
    user_id: str | None = None
    note: str | None = None
    confirmed: bool = False  # a detected event the user confirmed (or a manual one)

    @property
    def detected(self) -> bool:
        return self.source is EventSource.DETECTED

    def as_dict(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "event_type": self.event_type.value,
            "at": self.at.isoformat(),
            "source": self.source.value,
            "user_id": self.user_id,
            "note": self.note,
            "confirmed": self.confirmed,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> CareEvent:
        return cls(
            event_id=str(data["event_id"]),
            event_type=EventType(data["event_type"]),
            at=datetime.fromisoformat(str(data["at"])),
            source=EventSource(data["source"]),
            user_id=data.get("user_id"),
            note=data.get("note"),
            confirmed=bool(data.get("confirmed", False)),
        )


class EventNotFoundError(KeyError):
    """No event with that id."""


def _sorted(events: Iterable[CareEvent]) -> list[CareEvent]:
    return sorted(events, key=lambda e: (e.at, e.event_id))


def record(events: Sequence[CareEvent], new: CareEvent) -> tuple[list[CareEvent], CareEvent]:
    """Add a manual event, merging it with a nearby detected one of the same type.

    Returns the new event list and the event that now represents the action (the merged detected
    event, or ``new``). Duplicate ids are rejected by replacing the older event.
    """
    if new.event_type in MERGEABLE and not new.detected:
        nearby = [
            e
            for e in events
            if e.event_type is new.event_type and e.detected and abs(e.at - new.at) <= MERGE_WINDOW
        ]
        if nearby:
            target = min(nearby, key=lambda e: abs(e.at - new.at))
            merged = replace(
                target,
                confirmed=True,
                user_id=new.user_id or target.user_id,
                note=new.note or target.note,
            )
            return _sorted([merged if e is target else e for e in events]), merged
    kept = [e for e in events if e.event_id != new.event_id]
    added = new if new.detected else replace(new, confirmed=True)
    return _sorted([*kept, added]), added


def update(
    events: Sequence[CareEvent],
    event_id: str,
    *,
    at: datetime | None = None,
    note: str | None = None,
    event_type: EventType | None = None,
) -> tuple[list[CareEvent], CareEvent]:
    """Move, retype or annotate an event. Editing a detected event confirms it."""
    for event in events:
        if event.event_id == event_id:
            changed = replace(
                event,
                at=at or event.at,
                note=note if note is not None else event.note,
                event_type=event_type or event.event_type,
                confirmed=True,
            )
            return _sorted([changed if e is event else e for e in events]), changed
    raise EventNotFoundError(event_id)


def delete(events: Sequence[CareEvent], event_id: str) -> tuple[list[CareEvent], CareEvent]:
    """Remove an event; returns the remaining events and the removed one."""
    for event in events:
        if event.event_id == event_id:
            return [e for e in events if e is not event], event
    raise EventNotFoundError(event_id)


def last(events: Iterable[CareEvent], event_type: EventType) -> CareEvent | None:
    """Most recent event of a type."""
    matching = [e for e in events if e.event_type is event_type]
    return max(matching, key=lambda e: (e.at, e.event_id)) if matching else None
