"""Plant status and task candidates from the latest readings.

M1 has only the deterministic fallback: no learned watering threshold exists yet, so the
integration never says "water". Below a cautious absolute level it asks to check the soil, and it
reports a sensor that stopped sending data. Learned thresholds and forecasts arrive in M2.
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


@dataclass(frozen=True, slots=True)
class PlantResult:
    status: PlantStatus
    reasons: tuple[str, ...]
    check_soil_below: float | None
    learning: LearningStage
    cycles: int
    tasks: tuple[TaskCandidate, ...] = field(default_factory=tuple)
    dry_since: datetime | None = None

    @property
    def needs_attention(self) -> bool:
        return self.status not in (PlantStatus.OK, PlantStatus.ARCHIVED)


def check_soil_level(inputs: PlantInputs) -> float:
    """Manual threshold wins; otherwise the cautious level for the watering style."""
    if inputs.manual_threshold is not None:
        return inputs.manual_threshold
    return FALLBACK_CHECK_SOIL[inputs.profile.watering_style]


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
        )

    dry_since = inputs.dry_since
    if inputs.moisture >= level + DRY_SPELL_HYSTERESIS:
        dry_since = None
    elif inputs.moisture < level and dry_since is None:
        dry_since = inputs.now
    if inputs.moisture < level and dry_since is not None:
        # One occurrence per dry spell: once checked off it stays hidden until the soil was wet.
        task = TaskCandidate(
            key=task_key(
                inputs.plant_id, TaskType.CHECK_SOIL, dry_since.isoformat(timespec="minutes")
            ),
            plant_id=inputs.plant_id,
            task_type=TaskType.CHECK_SOIL,
            due=today,
            severity=Severity.WARNING,
            reasons=("below_fallback_level",),
        )
        return PlantResult(
            PlantStatus.CHECK_SOIL,
            ("below_fallback_level",),
            level,
            learning,
            inputs.cycles,
            (task,),
            dry_since,
        )
    return PlantResult(PlantStatus.OK, (), level, learning, inputs.cycles, (), dry_since)


def _learning(inputs: PlantInputs) -> LearningStage:
    if not inputs.has_soil_sensor or inputs.moisture_reported_at is None:
        return LearningStage.NO_DATA
    return LearningStage.READY if inputs.cycles >= CYCLES_NEEDED else LearningStage.LEARNING
