"""Persisted data: care events, task state, sensor assignments, knowledge cache.

Versioned ``Store`` subclasses with migration hooks. Writes are coalesced with a short delay and
flushed by Home Assistant on shutdown, so a restart never loses events.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Final

from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store

from .const import DOMAIN, SAVE_DELAY_S
from .core.assignments import Assignment, Role
from .core.events import CareEvent
from .core.manual import Check, CheckAnswer
from .core.tasks import TaskState

STORAGE_VERSION: Final = 1
STORAGE_MINOR: Final = 5  # 1.2: air_acknowledged (D-060); 1.3: removed features (D-075)
# 1.4: to-do list and snoozing removed (D-081); 1.5: optional ``moisture`` of a check (D-098)
KNOWLEDGE_VERSION: Final = 1


def _dt(value: Any) -> datetime | None:
    return datetime.fromisoformat(str(value)) if value else None


class _VersionedStore(Store[dict[str, Any]]):
    async def _async_migrate_func(
        self, old_major_version: int, old_minor_version: int, old_data: dict[str, Any]
    ) -> dict[str, Any]:
        # 1.1 -> 1.2 only adds the optional ``air_acknowledged`` (empty when missing); 1.4 -> 1.5
        # only the optional ``moisture`` of a check.
        data = old_data
        if old_minor_version < 3 and "plants" in data:
            data = _drop_removed_features(data)
        if old_minor_version < 4:
            data = _drop_todo_list(data)
        return data


# Removed in 0.8 (D-072, D-073): the sensor checks and their stored traces.
REMOVED_TASKS: Final = (":check_sensor:", ":check_soil:silent-")
REMOVED_ANOMALIES: Final = ("sensor_silent", "sensor_moved", "forecast_off", "low_battery")
REMOVED_ROLES: Final = frozenset({"battery"})


def _removed_announcement(key: str) -> bool:
    if key.startswith("task:"):
        return any(part in key for part in REMOVED_TASKS)
    return key.startswith(tuple(f"anomaly:{kind}:" for kind in REMOVED_ANOMALIES))


def _drop_removed_features(data: dict[str, Any]) -> dict[str, Any]:
    """1.2 -> 1.3: forecast log, sensor-check tasks and announcements, battery assignments."""
    plants = {}
    for plant_id, old in (data.get("plants") or {}).items():
        rec = {k: v for k, v in old.items() if k not in ("forecast_log", "log_cycle")}
        tasks = rec.get("tasks") or {}
        rec["tasks"] = {k: v for k, v in tasks.items() if not any(p in k for p in REMOVED_TASKS)}
        announced = rec.get("announced") or {}
        rec["announced"] = {k: v for k, v in announced.items() if not _removed_announcement(k)}
        plants[plant_id] = rec
    assignments = [a for a in data.get("assignments", []) if a.get("role") not in REMOVED_ROLES]
    return data | {"plants": plants, "assignments": assignments}


SNOOZE_FIELDS: Final = ("snoozed_until", "snoozed_severity")


def _drop_todo_list(data: dict[str, Any]) -> dict[str, Any]:
    """1.3 -> 1.4: the user's own to-do items and snoozes go with the to-do list (D-081)."""
    plants = {
        plant_id: rec
        | {
            "tasks": {
                key: {k: v for k, v in state.items() if k not in SNOOZE_FIELDS}
                for key, state in (rec.get("tasks") or {}).items()
            }
        }
        for plant_id, rec in (data.get("plants") or {}).items()
    }
    return {k: v for k, v in data.items() if k != "user_items"} | {"plants": plants}


@dataclass
class PlantRecord:
    events: list[CareEvent] = field(default_factory=list)
    tasks: dict[str, TaskState] = field(default_factory=dict)
    dry_since: datetime | None = None
    below_floor_since: datetime | None = None
    # Ids of detected waterings the user deleted: never detected again.
    rejected: list[str] = field(default_factory=list)
    added: datetime | None = None  # first seen; routines never done count from here
    air_since: dict[str, datetime] = field(default_factory=dict)  # start of air problems
    # Air problem -> start of the episode whose task was checked off (D-060).
    air_acknowledged: dict[str, datetime] = field(default_factory=dict)
    checks: list[Check] = field(default_factory=list)  # answers for plants without a sensor
    announced: dict[str, str] = field(default_factory=dict)  # key -> ISO date first announced


class SoilMateStore:
    """In-memory view of the stored data with typed accessors."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self._store = _VersionedStore(
            hass, STORAGE_VERSION, f"{DOMAIN}.{entry_id}", minor_version=STORAGE_MINOR
        )
        self.plants: dict[str, PlantRecord] = {}
        self.assignments: list[Assignment] = []
        self.summary: dict[str, str] = {}  # {"at": iso, "text": ...}

    async def async_load(self) -> None:
        data = await self._store.async_load() or {}
        self.plants = {
            plant_id: PlantRecord(
                events=[CareEvent.from_dict(e) for e in rec.get("events", [])],
                tasks={k: TaskState.from_dict(v) for k, v in rec.get("tasks", {}).items()},
                dry_since=_dt(rec.get("dry_since")),
                below_floor_since=_dt(rec.get("below_floor_since")),
                rejected=list(rec.get("rejected", [])),
                added=_dt(rec.get("added")),
                checks=[
                    Check(
                        datetime.fromisoformat(c["at"]),
                        CheckAnswer(c["answer"]),
                        c.get("moisture"),
                    )
                    for c in rec.get("checks", [])
                ],
                announced=dict(rec.get("announced") or {}),
                air_since={
                    k: v for k, raw in (rec.get("air_since") or {}).items() if (v := _dt(raw))
                },
                air_acknowledged={
                    k: v
                    for k, raw in (rec.get("air_acknowledged") or {}).items()
                    if (v := _dt(raw))
                },
            )
            for plant_id, rec in data.get("plants", {}).items()
        }
        self.assignments = [
            Assignment.from_dict(a) for a in data.get("assignments", []) if a.get("role") in Role
        ]
        self.summary = dict(data.get("summary") or {})

    def plant(self, plant_id: str) -> PlantRecord:
        return self.plants.setdefault(plant_id, PlantRecord())

    def _data(self) -> dict[str, Any]:
        return {
            "plants": {
                plant_id: {
                    "events": [e.as_dict() for e in rec.events],
                    "tasks": {k: v.as_dict() for k, v in rec.tasks.items()},
                    "dry_since": rec.dry_since.isoformat() if rec.dry_since else None,
                    "below_floor_since": rec.below_floor_since.isoformat()
                    if rec.below_floor_since
                    else None,
                    "rejected": rec.rejected,
                    "added": rec.added.isoformat() if rec.added else None,
                    "air_since": {k: v.isoformat() for k, v in rec.air_since.items()},
                    "air_acknowledged": {k: v.isoformat() for k, v in rec.air_acknowledged.items()},
                    "checks": [
                        {"at": c.at.isoformat(), "answer": c.answer.value}
                        | ({} if c.moisture is None else {"moisture": c.moisture})
                        for c in rec.checks
                    ],
                    "announced": rec.announced,
                }
                for plant_id, rec in self.plants.items()
            },
            "assignments": [a.as_dict() for a in self.assignments],
            "summary": self.summary,
        }

    @callback
    def async_schedule_save(self) -> None:
        self._store.async_delay_save(self._data, SAVE_DELAY_S)

    async def async_save(self) -> None:
        await self._store.async_save(self._data())

    async def async_remove(self) -> None:
        await self._store.async_remove()


class KnowledgeCache:
    """Per-species external data with fetch time; lets the integration work offline."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self._store = _VersionedStore(hass, KNOWLEDGE_VERSION, f"{DOMAIN}.{entry_id}.knowledge")
        self.items: dict[str, dict[str, Any]] = {}

    async def async_load(self) -> None:
        self.items = (await self._store.async_load() or {}).get("items", {})

    def get(self, key: str) -> dict[str, Any] | None:
        return self.items.get(key)

    @callback
    def async_put(self, key: str, value: dict[str, Any]) -> None:
        self.items[key] = value
        self._store.async_delay_save(self._data, SAVE_DELAY_S)

    @callback
    def async_drop(self, keys: list[str]) -> None:
        """Forget entries (e.g. of a data source no longer used)."""
        if not keys:
            return
        for key in keys:
            self.items.pop(key, None)
        self._store.async_delay_save(self._data, SAVE_DELAY_S)

    def _data(self) -> dict[str, Any]:
        return {"items": self.items}

    async def async_save(self) -> None:
        await self._store.async_save(self._data())

    async def async_remove(self) -> None:
        await self._store.async_remove()
