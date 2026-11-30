"""Plant status and task candidates from the latest readings.

Before a pot is calibrated there is no learned watering threshold. Below a cautious level it asks to
check the soil. Below an absolute safety floor per watering style (soil that is dry for any pot),
held for a while so a single dropout reading cannot trigger it, it says "water now" even while the
pot is still learning (decision D-035). It also reports a sensor that stopped sending data.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum
from typing import Final

from .events import CareEvent
from .profile import CareProfile, WateringStyle
from .tasks import Severity, TaskCandidate, TaskType, task_key


class PlantStatus(StrEnum):
    """Overall state shown on the plant's status sensor."""

    OK = "ok"
    CHECK_SOIL = "check_soil"
    WATER_SOON = "water_soon"
    WATER_NOW = "water_now"
    TOO_WET = "too_wet"
    FERTILIZE = "fertilize"
    AIR_TOO_DRY = "air_too_dry"
    CHECK_SENSOR = "check_sensor"
    NO_SENSOR = "no_sensor"
    ARCHIVED = "archived"


class LearningStage(StrEnum):
    NO_DATA = "no_data"
    LEARNING = "learning"
    READY = "ready"


# Cautious fallback levels (% on the sensor) before a pot is calibrated. They only ever produce a
# "check the soil" task, never "water", because percentages differ a lot between pots.
FALLBACK_CHECK_SOIL: Final = {
    WateringStyle.KEEP_MOIST: 25.0,
    WateringStyle.TOP_DRY: 20.0,
    WateringStyle.MOSTLY_DRY: 15.0,
}
# Absolute safety floor (% on the sensor): below it the soil is dry whatever the pot, so the status is
# "water now" even before calibration. Learned thresholds are never set below it (M2).
SAFETY_FLOOR: Final = {
    WateringStyle.KEEP_MOIST: 15.0,
    WateringStyle.TOP_DRY: 10.0,
    WateringStyle.MOSTLY_DRY: 5.0,
}
# The floor counts only after the moisture stayed below it this long (single dropouts read 0-10 %).
FLOOR_CONFIRM: Final = timedelta(hours=1)
# Once confirmed, the floor spell ends only this far above the floor (integer sensor steps flap).
FLOOR_HYSTERESIS: Final = 3.0
DEFAULT_STALE_AFTER: Final = timedelta(hours=12)
# A dry spell ends only when the soil is this far above the check level (avoids flapping).
DRY_SPELL_HYSTERESIS: Final = 5.0
CYCLES_NEEDED: Final = 2


@dataclass(frozen=True, slots=True)
class PlantInputs:
    """Everything the status needs; ``now`` is passed in, never read."""

    plant_id: str
    now: datetime
    profile: CareProfile
    has_soil_sensor: bool
    moisture: float | None
    moisture_reported_at: datetime | None
    last_watering: CareEvent | None = None
    manual_threshold: float | None = None
    stale_after: timedelta = DEFAULT_STALE_AFTER
    archived: bool = False
    cycles: int = 0
    dry_since: datetime | None = None
    below_floor_since: datetime | None = None
    safety_floor: float | None = None  # per-plant override of SAFETY_FLOOR


@dataclass(frozen=True, slots=True)
class PlantResult:
    status: PlantStatus
    reasons: tuple[str, ...]
    check_soil_below: float | None
    learning: LearningStage
    cycles: int
    tasks: tuple[TaskCandidate, ...] = field(default_factory=tuple)
    dry_since: datetime | None = None
    below_floor_since: datetime | None = None
    water_now_below: float | None = None

    @property
    def needs_attention(self) -> bool:
        return self.status not in (PlantStatus.OK, PlantStatus.ARCHIVED)


def safety_floor(inputs: PlantInputs) -> float:
    """Per-plant override, otherwise the absolute floor for the watering style."""
    if inputs.safety_floor is not None:
        return inputs.safety_floor
    return SAFETY_FLOOR[inputs.profile.watering_style]


def check_soil_level(inputs: PlantInputs) -> float:
    """Manual threshold wins, otherwise the cautious level; never below the safety floor."""
    if inputs.manual_threshold is not None:
        level = inputs.manual_threshold
    else:
        level = FALLBACK_CHECK_SOIL[inputs.profile.watering_style]
    return max(level, safety_floor(inputs))


def evaluate(inputs: PlantInputs) -> PlantResult:
    """Status, reasons and task candidates for one plant."""
    learning = _learning(inputs)
    if inputs.archived:
        return PlantResult(PlantStatus.ARCHIVED, (), None, learning, inputs.cycles)
    if not inputs.has_soil_sensor:
        return PlantResult(
            PlantStatus.NO_SENSOR, ("no_soil_sensor",), None, learning, inputs.cycles
        )

    level = check_soil_level(inputs)
    floor = safety_floor(inputs)
    today = inputs.now.date()

    stale = inputs.moisture_reported_at is None or (
        inputs.now - inputs.moisture_reported_at > inputs.stale_after
    )
    if inputs.moisture is None or stale:
        since = (
            inputs.moisture_reported_at.date().isoformat()
            if inputs.moisture_reported_at
            else "never"
        )
        task = TaskCandidate(
            key=task_key(inputs.plant_id, TaskType.CHECK_SENSOR, since),
            plant_id=inputs.plant_id,
            task_type=TaskType.CHECK_SENSOR,
            due=today,
            severity=Severity.WARNING,
            reasons=("no_recent_data",),
        )
        return PlantResult(
            PlantStatus.CHECK_SENSOR,
            ("no_recent_data",),
            level,
            learning,
            inputs.cycles,
            (task,),
            inputs.dry_since,
            inputs.below_floor_since,
            floor,
        )

    dry_since = inputs.dry_since
    if inputs.moisture >= level + DRY_SPELL_HYSTERESIS:
        dry_since = None
    elif inputs.moisture < level and dry_since is None:
        dry_since = inputs.now
    below_floor_since = inputs.below_floor_since
    confirmed = below_floor_since is not None and inputs.now - below_floor_since >= FLOOR_CONFIRM
    if inputs.moisture >= floor + (FLOOR_HYSTERESIS if confirmed else 0.0):
        below_floor_since = None
        confirmed = False
    elif below_floor_since is None:
        below_floor_since = inputs.now

    if inputs.moisture < level and dry_since is not None:
        # One occurrence per dry spell: once checked off it stays hidden until the soil was wet.
        spell = dry_since.isoformat(timespec="minutes")
        if confirmed or (
            below_floor_since is not None and inputs.now - below_floor_since >= FLOOR_CONFIRM
        ):
            task = TaskCandidate(
                key=task_key(inputs.plant_id, TaskType.WATER, spell),
                plant_id=inputs.plant_id,
                task_type=TaskType.WATER,
                due=today,
                severity=Severity.CRITICAL,
                reasons=("below_safety_floor",),
            )
            status, reason = PlantStatus.WATER_NOW, "below_safety_floor"
        else:
            task = TaskCandidate(
                key=task_key(inputs.plant_id, TaskType.CHECK_SOIL, spell),
                plant_id=inputs.plant_id,
                task_type=TaskType.CHECK_SOIL,
                due=today,
                severity=Severity.WARNING,
                reasons=("below_fallback_level",),
            )
            status, reason = PlantStatus.CHECK_SOIL, "below_fallback_level"
        return PlantResult(
            status,
            (reason,),
            level,
            learning,
            inputs.cycles,
            (task,),
            dry_since,
            below_floor_since,
            floor,
        )
    return PlantResult(
        PlantStatus.OK,
        (),
        level,
        learning,
        inputs.cycles,
        (),
        dry_since,
        below_floor_since,
        floor,
    )


def _learning(inputs: PlantInputs) -> LearningStage:
    if not inputs.has_soil_sensor or inputs.moisture_reported_at is None:
        return LearningStage.NO_DATA
    return LearningStage.READY if inputs.cycles >= CYCLES_NEEDED else LearningStage.LEARNING
