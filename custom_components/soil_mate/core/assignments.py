"""Sensor assignment history.

Sensors move between pots. Each assignment has a validity period, so readings taken before a move
belong to the plant the sensor was in at the time (brief section 6.1).
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import datetime
from enum import StrEnum
from typing import Any


class Role(StrEnum):
    """What a sensor entity measures for a plant."""

    SOIL_MOISTURE = "soil_moisture"
    CONDUCTIVITY = "conductivity"
    SOIL_TEMPERATURE = "soil_temperature"
    ILLUMINANCE = "illuminance"
    BATTERY = "battery"
    AIR_HUMIDITY = "air_humidity"
    AIR_TEMPERATURE = "air_temperature"


@dataclass(frozen=True, slots=True)
class Assignment:
    """``entity_id`` served ``role`` for ``plant_id`` from ``start`` until ``end`` (open if None)."""

    plant_id: str
    role: Role
    entity_id: str
    start: datetime
    end: datetime | None = None

    def active_at(self, at: datetime) -> bool:
        return self.start <= at and (self.end is None or at < self.end)

    def as_dict(self) -> dict[str, Any]:
        return {
            "plant_id": self.plant_id,
            "role": self.role.value,
            "entity_id": self.entity_id,
            "start": self.start.isoformat(),
            "end": self.end.isoformat() if self.end else None,
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Assignment:
        return cls(
            plant_id=str(data["plant_id"]),
            role=Role(data["role"]),
            entity_id=str(data["entity_id"]),
            start=datetime.fromisoformat(str(data["start"])),
            end=datetime.fromisoformat(str(data["end"])) if data.get("end") else None,
        )


def current(history: Iterable[Assignment], plant_id: str) -> dict[Role, str]:
    """Open assignments of one plant."""
    return {a.role: a.entity_id for a in history if a.plant_id == plant_id and a.end is None}


def apply(
    history: Sequence[Assignment],
    plant_id: str,
    wanted: Mapping[Role, str | None],
    at: datetime,
) -> tuple[list[Assignment], set[Role]]:
    """Make the plant's open assignments match ``wanted``; return new history and changed roles.

    Roles not in ``wanted`` are left alone. A role mapped to ``None`` is unassigned.
    """
    result: list[Assignment] = []
    changed: set[Role] = set()
    open_roles = current(history, plant_id)
    for item in history:
        is_open = item.plant_id == plant_id and item.end is None and item.role in wanted
        if is_open and wanted[item.role] != item.entity_id:
            result.append(replace(item, end=at))
            changed.add(item.role)
            continue
        result.append(item)
    for role, entity_id in wanted.items():
        if entity_id and open_roles.get(role) != entity_id:
            result.append(Assignment(plant_id, role, entity_id, at))
            changed.add(role)
    return result, changed


def close_all(history: Sequence[Assignment], plant_id: str, at: datetime) -> list[Assignment]:
    """End every open assignment of a plant (archiving, deletion)."""
    return [replace(a, end=at) if a.plant_id == plant_id and a.end is None else a for a in history]


def owner_at(history: Iterable[Assignment], entity_id: str, role: Role, at: datetime) -> str | None:
    """Which plant ``entity_id`` served in ``role`` at ``at``."""
    for item in history:
        if item.entity_id == entity_id and item.role is role and item.active_at(at):
            return item.plant_id
    return None


def shared_soil_sensors(by_plant: Mapping[str, Mapping[Role, str]]) -> dict[str, list[str]]:
    """Soil moisture entities used by more than one active plant: ``{entity_id: [plant_ids]}``."""
    users: dict[str, list[str]] = {}
    for plant_id, roles in by_plant.items():
        entity_id = roles.get(Role.SOIL_MOISTURE)
        if entity_id:
            users.setdefault(entity_id, []).append(plant_id)
    return {e: sorted(p) for e, p in users.items() if len(p) > 1}
