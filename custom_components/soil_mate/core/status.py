"""Plant status and task candidates from the latest reading and what was learned about the pot.

Learning (fewer than 2 cycles since the last reset): below a cautious level per watering style the
task is "check the soil". Calibrated: below the learned threshold the task is "water", and the
status is "water soon" when the forecast reaches the threshold within a day (no task yet: the soil
is still above the threshold). In both modes, soil below the absolute safety floor for an hour is
"water now" (decision D-035). The reading is taken as given: a plant with no value at all shows
"no data", without an alarm or tasks (D-072).

A need sets the status only while its task is open (D-092): once the task is checked off for that
occurrence, the status falls back to the next need with an open task, else to the soil's state
without a task (``base``: "water soon" or "ok"); the need stays in the reasons. "Needs attention"
means the plant has an open task. See ``resolve``.

A "still moist" answer to a soil task of a pot with a sensor (D-098) holds the soil tasks of the
running cycle: none until the reading has dropped ``RECHECK_DROP`` below the answer and
``RECHECK_AFTER`` has passed, or ``RECHECK_LATEST`` has passed (below the safety floor:
``RECHECK_AFTER`` alone). Then the task comes back as a new occurrence. A watering ends the hold.
"""

from __future__ import annotations

from collections.abc import Container, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import UTC, date, datetime, timedelta, tzinfo
from enum import StrEnum
from typing import Final

from .air import AirProblem, AirResult
from .anomalies import Anomaly, AnomalySeverity, AnomalyType
from .events import CareEvent
from .forecast import Confidence, Forecast
from .limits import FALLBACK_CHECK_SOIL, SAFETY_FLOOR
from .manual import CONFIDENT_CYCLES, Check, CheckAnswer, NextCheck
from .profile import CareProfile
from .tasks import Severity, TaskCandidate, TaskState, TaskStatus, TaskType, task_key

__all__ = ["FALLBACK_CHECK_SOIL", "SAFETY_FLOOR"]


class PlantStatus(StrEnum):
    """Overall state shown on the plant's status sensor."""

    OK = "ok"
    CHECK_SOIL = "check_soil"
    WATER_SOON = "water_soon"
    WATER_NOW = "water_now"
    TOO_WET = "too_wet"
    FERTILIZE = "fertilize"
    AIR_TOO_DRY = "air_too_dry"
    NO_DATA = "no_data"
    NO_SENSOR = "no_sensor"
    ARCHIVED = "archived"
    TOO_COLD = "too_cold"
    TOO_HOT = "too_hot"


class LearningStage(StrEnum):
    NO_DATA = "no_data"
    LEARNING = "learning"
    READY = "ready"


class ThresholdKind(StrEnum):
    FALLBACK = "fallback"  # cautious level, "check the soil"
    LEARNED = "learned"  # wet anchor x factor, "water"
    MANUAL = "manual"


# The floor counts only after the moisture stayed below it this long (single dropouts read 0-10 %).
FLOOR_CONFIRM: Final = timedelta(hours=1)
# Once confirmed, the floor spell ends only this far above the floor (integer sensor steps flap).
FLOOR_HYSTERESIS: Final = 3.0
# A dry spell ends only when the soil is this far above the check level (avoids flapping).
DRY_SPELL_HYSTERESIS: Final = 5.0
CYCLES_NEEDED: Final = 2
WATER_SOON_WITHIN: Final = timedelta(hours=24)
# A pot watered this recently but still reading low gets "check the soil", not another "water".
AFTER_WATERING_GRACE: Final = timedelta(hours=24)
# Right after a watering the sensor may not have reported the rise yet, and its first readings
# jump (23 -> 5 -> 11 -> 29 % within minutes): no soil task for this long (D-092).
WATERING_SETTLE: Final = timedelta(hours=1)
# After "still moist" (D-098): ask again once the soil dried this much further, not before a day,
# and at the latest after three days whatever the reading (the probe may sit apart from the
# roots). Below the safety floor a day is enough.
RECHECK_DROP: Final = 3.0
RECHECK_AFTER: Final = timedelta(hours=24)
RECHECK_LATEST: Final = timedelta(hours=72)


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
    archived: bool = False
    cycles: int = 0
    dry_since: datetime | None = None
    below_floor_since: datetime | None = None
    safety_floor: float | None = None  # per-plant override of SAFETY_FLOOR
    learned_threshold: float | None = None  # set once the pot is calibrated
    forecast: Forecast | None = None
    cycle_start: datetime | None = None  # start of the running drying cycle
    last_check: Check | None = None  # the latest answer to a soil task (D-098)
    # Home Assistant's time zone: task due dates are local days (passed in, never read).
    local_tz: tzinfo = UTC

    @property
    def calibrated(self) -> bool:
        return self.learned_threshold is not None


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
    threshold_kind: ThresholdKind | None = None
    forecast: Forecast | None = None
    # The status without any task: what the plant shows once its tasks are done (D-092).
    base: PlantStatus | None = None
    # Keys of this result's tasks that were checked off (set by ``resolve``).
    done: frozenset[str] = frozenset()

    @property
    def open_tasks(self) -> tuple[TaskCandidate, ...]:
        return tuple(t for t in self.tasks if t.key not in self.done)

    @property
    def needs_attention(self) -> bool:
        """The plant has a task to do (D-092)."""
        return self.status is not PlantStatus.ARCHIVED and bool(self.open_tasks)


def safety_floor(inputs: PlantInputs) -> float:
    """Per-plant override, otherwise the absolute floor for the watering style."""
    if inputs.safety_floor is not None:
        return inputs.safety_floor
    return SAFETY_FLOOR[inputs.profile.watering_style]


def threshold(inputs: PlantInputs) -> tuple[float, ThresholdKind]:
    """Manual wins, then learned, then the cautious level; never below the safety floor."""
    if inputs.manual_threshold is not None:
        level, kind = inputs.manual_threshold, ThresholdKind.MANUAL
    elif inputs.learned_threshold is not None:
        level, kind = inputs.learned_threshold, ThresholdKind.LEARNED
    else:
        level = FALLBACK_CHECK_SOIL[inputs.profile.watering_style]
        kind = ThresholdKind.FALLBACK
    return max(level, safety_floor(inputs)), kind


def check_soil_level(inputs: PlantInputs) -> float:
    return threshold(inputs)[0]


def evaluate(inputs: PlantInputs) -> PlantResult:  # noqa: PLR0911 (one branch per status)
    """Status, reasons and task candidates for one plant."""
    learning = _learning(inputs)
    if inputs.archived:
        return PlantResult(
            PlantStatus.ARCHIVED, (), None, learning, inputs.cycles, base=PlantStatus.ARCHIVED
        )
    if not inputs.has_soil_sensor:
        return PlantResult(
            PlantStatus.NO_SENSOR,
            ("no_soil_sensor",),
            None,
            learning,
            inputs.cycles,
            base=PlantStatus.NO_SENSOR,
        )

    level, kind = threshold(inputs)
    floor = safety_floor(inputs)

    def local_day(moment: datetime) -> date:
        return moment.astimezone(inputs.local_tz).date()

    def result(
        status: PlantStatus,
        reasons: tuple[str, ...] = (),
        tasks: tuple[TaskCandidate, ...] = (),
        dry_since: datetime | None = None,
        below_floor_since: datetime | None = None,
    ) -> PlantResult:
        return PlantResult(
            status,
            reasons,
            level,
            learning,
            inputs.cycles,
            tasks,
            dry_since,
            below_floor_since,
            floor,
            kind,
            inputs.forecast,
            base=status,
        )

    def task(
        task_type: TaskType,
        occurrence: str,
        severity: Severity,
        reason: str,
        started: datetime | None = None,
    ) -> TaskCandidate:
        """A task due on the local day its need began (an overdue task stays overdue)."""
        begin = started or inputs.now
        return TaskCandidate(
            key=task_key(inputs.plant_id, task_type, occurrence),
            plant_id=inputs.plant_id,
            task_type=task_type,
            due=local_day(begin),
            severity=severity,
            reasons=(reason,),
            started=begin,
        )

    if inputs.moisture is None:
        # Nothing known about the soil: no alarm and no tasks; the spells wait for a value.
        return result(
            PlantStatus.NO_DATA, ("no_data",), (), inputs.dry_since, inputs.below_floor_since
        )

    moisture = inputs.moisture
    dry_since = inputs.dry_since
    if moisture >= level + DRY_SPELL_HYSTERESIS:
        dry_since = None
    elif moisture < level and dry_since is None:
        dry_since = inputs.now
    below_floor_since = inputs.below_floor_since
    latched = below_floor_since is not None and inputs.now - below_floor_since >= FLOOR_CONFIRM
    if moisture >= floor + (FLOOR_HYSTERESIS if latched else 0.0):
        below_floor_since = None
    elif below_floor_since is None:
        below_floor_since = inputs.now
    confirmed = below_floor_since is not None and inputs.now - below_floor_since >= FLOOR_CONFIRM

    spells = (dry_since, below_floor_since)
    occurrence = _occurrence(inputs, dry_since, moisture, floor_dry=confirmed)

    since_watering = inputs.now - inputs.cycle_start if inputs.cycle_start is not None else None
    settling = since_watering is not None and timedelta(0) <= since_watering < WATERING_SETTLE
    low = moisture < level and not settling
    forecast_soon = (
        inputs.calibrated
        and inputs.forecast is not None
        and inputs.forecast.due - inputs.now <= WATER_SOON_WITHIN
    )
    # The soil's state without a task, shown once a soil task is checked off (D-092): a
    # calibrated pot below its threshold gets "water" again later; while learning there is no
    # forecast to go by.
    quiet = (
        PlantStatus.WATER_SOON if inputs.calibrated and (low or forecast_soon) else PlantStatus.OK
    )

    def soil_need(task_type: TaskType, severity: Severity, reason: str) -> PlantResult:
        """Water or check task with the numbers its text shows (reading, level, floor)."""
        if not occurrence:  # held by a "still moist" answer: the need stays in the reasons
            return result(quiet, (reason,), (), *spells)
        # The need began with the dry spell, but not before the running cycle: a weak watering
        # may leave the old spell open, and its task must not be dated before the watering.
        started = dry_since
        if inputs.calibrated and inputs.cycle_start is not None and dry_since is not None:
            started = max(dry_since, inputs.cycle_start)
        need = PlantStatus.WATER_NOW if task_type is TaskType.WATER else PlantStatus.CHECK_SOIL
        soil = replace(
            task(task_type, occurrence, severity, reason, started),
            reasons=(reason, kind.value) if reason == "below_threshold" else (reason,),
            details=(("moisture", moisture), ("threshold", level), ("floor", floor)),
            need=need.value,
        )
        return replace(result(need, (reason,), (soil,), *spells), base=quiet)

    if low and confirmed:
        return soil_need(TaskType.WATER, Severity.CRITICAL, "below_safety_floor")
    if low and kind is not ThresholdKind.FALLBACK and inputs.calibrated:
        if since_watering is not None and since_watering < AFTER_WATERING_GRACE:
            return soil_need(TaskType.CHECK_SOIL, Severity.WARNING, "low_after_watering")
        return soil_need(TaskType.WATER, Severity.WARNING, "below_threshold")
    if low:
        return soil_need(TaskType.CHECK_SOIL, Severity.WARNING, "below_fallback_level")
    if forecast_soon:
        return result(PlantStatus.WATER_SOON, ("forecast",), (), *spells)
    return result(PlantStatus.OK, (), (), *spells)


# Soil tasks answered after a finger check (D-047, D-098): a check takes "dry, watered" or "still
# moist", a watering task also "still moist" (no watering is recorded then).
CHECK_REASONS: Final = ("estimated_check", "below_fallback_level", "low_after_watering")
WATER_REASONS: Final = ("below_threshold", "below_safety_floor")


def soil_answers(task: TaskCandidate) -> tuple[str, ...]:
    """The answers (``dry``, ``moist``) a task takes besides its own "done"."""
    first = task.reasons[0] if task.reasons else None
    if task.task_type is TaskType.CHECK_SOIL and first in CHECK_REASONS:
        return ("dry", "moist")
    if task.task_type is TaskType.WATER and first in WATER_REASONS:
        return ("moist",)
    return ()


def _occurrence(
    inputs: PlantInputs, dry_since: datetime | None, moisture: float, *, floor_dry: bool
) -> str:
    """The soil task's occurrence, or "" while a "still moist" answer holds it (D-098).

    One occurrence per drying cycle once calibrated, per dry spell while learning: a task checked
    off stays hidden until the soil was wet again. A hold that ended starts a new occurrence.
    """
    if inputs.calibrated and inputs.cycle_start is not None:
        occurrence = "cycle-" + inputs.cycle_start.isoformat(timespec="minutes")
    else:
        occurrence = (dry_since or inputs.now).isoformat(timespec="minutes")
    moist = _moist_answer(inputs)
    if moist is None:
        return occurrence
    if _held(moist, inputs.now, moisture, floor_dry=floor_dry):
        return ""
    return f"{occurrence}-moist-{moist.at.isoformat(timespec='minutes')}"


def _moist_answer(inputs: PlantInputs) -> Check | None:
    """The "still moist" answer that holds this cycle's soil tasks, if any: the latest answer,
    given after the last watering (a watering, recorded or detected, starts a new cycle)."""
    check = inputs.last_check
    if check is None or check.answer is not CheckAnswer.MOIST:
        return None
    starts = [inputs.cycle_start, inputs.last_watering.at if inputs.last_watering else None]
    if any(start is not None and check.at < start for start in starts):
        return None
    return check


def _held(check: Check, now: datetime, moisture: float, *, floor_dry: bool) -> bool:
    """True while a "still moist" answer keeps the soil task away (D-098)."""
    waited = now - check.at
    if waited >= RECHECK_LATEST:
        return False
    if waited < RECHECK_AFTER:
        return True
    if floor_dry or check.moisture is None:
        return False
    return moisture > check.moisture - RECHECK_DROP


def _learning(inputs: PlantInputs) -> LearningStage:
    if not inputs.has_soil_sensor:
        return LearningStage.NO_DATA
    if inputs.moisture_reported_at is None and inputs.cycles == 0:
        return LearningStage.NO_DATA
    return LearningStage.READY if inputs.cycles >= CYCLES_NEEDED else LearningStage.LEARNING


# Overall status: the most urgent need wins; everything else stays in the reasons.
PRIORITY: Final = (
    PlantStatus.WATER_NOW,
    PlantStatus.CHECK_SOIL,
    PlantStatus.TOO_WET,
    PlantStatus.WATER_SOON,
    PlantStatus.TOO_COLD,
    PlantStatus.TOO_HOT,
    PlantStatus.AIR_TOO_DRY,
    PlantStatus.FERTILIZE,
)


def add_care(
    result: PlantResult,
    *,
    plant_id: str,
    now: datetime,
    air: AirResult | None,
    air_since: Mapping[str, datetime],
    routine_tasks: Sequence[TaskCandidate],
    humidity_min: float,
    temperature_min: float,
    temperature_max: float,
    local_tz: tzinfo = UTC,
    acknowledged: Mapping[str, datetime] | None = None,
    humidifier: bool = False,
    wet_leaves_ok: bool = True,
    own_leaf_cleaning: bool = False,
) -> tuple[PlantResult, dict[str, datetime]]:
    """Add air problems and routine tasks to the soil result.

    An air problem gives the plant one task per episode (keyed by when it began, persisted in
    ``air_since``). Once checked off, the episode is acknowledged (``acknowledged``: problem ->
    episode start): it stays in the reasons, but gives no task and no longer sets the status until
    the air was fine again (D-060). Dry air also brings a spider mite check every week and a leaf
    rinse every two weeks for as long as it lasts. Each plant has its own tasks (D-084). Returns
    the combined result and the new ``air_since``.
    """
    if result.status is PlantStatus.ARCHIVED:
        return result, {}
    problems = air.problems if air else ()
    since = {p.value: air_since.get(p.value, now) for p in problems}
    done = acknowledged or {}
    tasks = list(result.tasks)
    reasons = list(result.reasons)
    for problem in problems:
        reasons.append(problem.value)
        if problem is AirProblem.TOO_DRY:
            tasks += _dry_air_care(
                plant_id,
                now,
                since[problem.value],
                humidity_min,
                local_tz,
                rinse=None if own_leaf_cleaning else wet_leaves_ok,
            )
        if done.get(problem.value) == since[problem.value]:
            continue  # checked off: no task, no status until the next episode
        occurrence = f"{problem.value}-{since[problem.value].isoformat(timespec='minutes')}"
        if problem is AirProblem.TOO_DRY:
            task_type = TaskType.AIR
            details = (("value", air.humidity_7d or 0.0), ("limit", humidity_min))  # type: ignore[union-attr]
        elif problem is AirProblem.TOO_COLD:
            task_type = TaskType.TEMPERATURE
            details = (("value", air.temperature_low_24h or 0.0), ("limit", temperature_min))  # type: ignore[union-attr]
        else:
            task_type = TaskType.TEMPERATURE
            details = (("value", air.temperature_high_24h or 0.0), ("limit", temperature_max))  # type: ignore[union-attr]
        tasks.append(
            TaskCandidate(
                key=task_key(plant_id, task_type, occurrence),
                plant_id=plant_id,
                task_type=task_type,
                due=since[problem.value].astimezone(local_tz).date(),
                severity=Severity.INFO,
                reasons=(problem.value,)
                if humidifier or problem is not AirProblem.TOO_DRY
                else (problem.value, "no_humidifier"),
                details=details,
                started=since[problem.value],
                need=problem.value,
            )
        )
    for task in routine_tasks:
        if task.task_type is TaskType.FERTILIZE:
            reasons.append("fertilize_due")
            task = replace(task, need=PlantStatus.FERTILIZE.value)  # noqa: PLW2901
        tasks.append(task)
    combined = replace(result, reasons=tuple(reasons), tasks=tuple(tasks))
    return replace(combined, status=_most_urgent(combined)), since


# Dry-air care while an episode lasts (D-060; intervals are assumptions, sources say "regularly").
MITE_CHECK_EVERY: Final = timedelta(days=7)
LEAF_RINSE_EVERY: Final = timedelta(days=14)
DRY_AIR_CARE: Final = {
    TaskType.CHECK_PESTS: MITE_CHECK_EVERY,
    TaskType.CLEAN: LEAF_RINSE_EVERY,
}


def _care_epoch(local_tz: tzinfo) -> datetime:
    return datetime(2024, 1, 1, tzinfo=local_tz)  # a Monday


def care_period(moment: datetime, every: timedelta, local_tz: tzinfo) -> int:
    """Number of the fixed calendar period (``every`` long, from a Monday) ``moment`` is in."""
    return int((moment - _care_epoch(local_tz)) / every)


def _dry_air_care(
    plant_id: str,
    now: datetime,
    since: datetime,
    humidity_min: float,
    local_tz: tzinfo,
    *,
    rinse: bool | None,
) -> list[TaskCandidate]:
    """The spider mite check and leaf rinse that dry air since ``since`` calls for now.

    Periods follow a fixed calendar (weeks from a Monday), so plants in one room are due on the
    same days. The first one comes once the air has been dry for a full period. ``rinse``: True rinse or wipe the leaves, False brush them dry (leaves that must
    stay dry), None no rinse (the plant has its own leaf-cleaning routine).
    """
    epoch = _care_epoch(local_tz)
    plans = [(TaskType.CHECK_PESTS, "spider_mites", MITE_CHECK_EVERY)]
    if rinse is not None:
        plans.append(
            (TaskType.CLEAN, "rinse_leaves" if rinse else "brush_leaves", LEAF_RINSE_EVERY)
        )
    tasks: list[TaskCandidate] = []
    for task_type, reason, every in plans:
        if now - since < every:
            continue
        period = care_period(now, every, local_tz)
        start = max(epoch + period * every, since + every)
        tasks.append(
            TaskCandidate(
                key=task_key(plant_id, task_type, f"{reason}-p{period}"),
                plant_id=plant_id,
                task_type=task_type,
                due=start.astimezone(local_tz).date(),
                severity=Severity.INFO,
                reasons=(reason,),
                details=(("limit", humidity_min),),
                started=start,
            )
        )
    return tasks


def room_states_per_plant(
    states: Mapping[str, Mapping[str, TaskState]],
    humidity_sensors: Mapping[str, str],
    local_tz: tzinfo,
) -> dict[str, dict[str, TaskState]]:
    """Task states of each plant, with the room tasks of 0.8 and older handed to every plant.

    Up to 0.8 the dry-air care of plants sharing a humidity sensor was one task per room, keyed
    ``room:<type>:<sensor>:<reason>-<start>`` and kept with the first plant (D-051). Since D-084
    every plant has its own task for the same period, so a room's spider mite check or leaf rinse
    that was done stays done for each plant using that sensor. Room air tasks are dropped: their
    episode was acknowledged on every plant already (D-060).
    """
    result = {plant_id: dict(plant_states) for plant_id, plant_states in states.items()}
    for plant_states in result.values():
        for key in [k for k in plant_states if k.startswith("room:")]:
            state = plant_states.pop(key)
            try:
                _room, kind, sensor, rest = key.split(":", 3)
                reason, stamp = rest.split("-", 1)
                task_type = TaskType(kind)
                started = datetime.fromisoformat(stamp)
            except ValueError:
                continue
            every = DRY_AIR_CARE.get(task_type)
            if every is None or state.status is not TaskStatus.DONE:
                continue
            period = care_period(started, every, local_tz)
            for plant_id, sensor_id in humidity_sensors.items():
                if sensor_id == sensor and plant_id in result:
                    new_key = task_key(plant_id, task_type, f"{reason}-p{period}")
                    result[plant_id].setdefault(new_key, replace(state, key=new_key))
    return result


def manual_result(
    plant_id: str,
    now: datetime,
    plan: NextCheck,
    *,
    archived: bool = False,
    local_tz: tzinfo = UTC,
) -> PlantResult:
    """Status of a plant without a soil sensor: "check the soil" once the estimate is due."""
    learning = (
        LearningStage.READY if plan.learned_cycles >= CONFIDENT_CYCLES else (LearningStage.LEARNING)
    )
    confidence = Confidence.MEDIUM if plan.learned_cycles >= CONFIDENT_CYCLES else Confidence.LOW
    forecast = Forecast(plan.due, plan.earliest, plan.latest, confidence, "estimate", 0.0)
    if archived:
        return PlantResult(
            PlantStatus.ARCHIVED, (), None, learning, plan.learned_cycles, base=PlantStatus.ARCHIVED
        )
    if now < plan.due:
        return PlantResult(
            PlantStatus.OK,
            (),
            None,
            learning,
            plan.learned_cycles,
            forecast=forecast,
            base=PlantStatus.OK,
        )
    task = TaskCandidate(
        key=task_key(plant_id, TaskType.CHECK_SOIL, f"manual-{plan.occurrence}"),
        plant_id=plant_id,
        task_type=TaskType.CHECK_SOIL,
        due=plan.due.astimezone(local_tz).date(),
        severity=Severity.WARNING,
        reasons=("estimated_check",),
        started=plan.due,
        need=PlantStatus.CHECK_SOIL.value,
    )
    return PlantResult(
        PlantStatus.CHECK_SOIL,
        ("estimated_check",),
        None,
        learning,
        plan.learned_cycles,
        (task,),
        forecast=forecast,
        base=PlantStatus.OK,
    )


ANOMALY_TASKS: Final = {
    AnomalyType.WET_TOO_LONG: TaskType.CHECK_SOIL,  # standing water, drainage
}
ANOMALY_STATUS: Final = {AnomalyType.WET_TOO_LONG: PlantStatus.TOO_WET}


def with_anomalies(
    result: PlantResult, plant_id: str, anomalies: Sequence[Anomaly], today: date
) -> PlantResult:
    """Anomalies as reasons; wet soil for too long is the "too wet" status; some get a task."""
    reasons = list(result.reasons)
    tasks = list(result.tasks)
    for anomaly in anomalies:
        reasons.append(anomaly.kind.value)
        if (task_type := ANOMALY_TASKS.get(anomaly.kind)) is not None:
            tasks.append(
                TaskCandidate(
                    key=task_key(plant_id, task_type, anomaly.key),
                    plant_id=plant_id,
                    task_type=task_type,
                    due=today,
                    severity=Severity.CRITICAL
                    if anomaly.severity is AnomalySeverity.CRITICAL
                    else Severity.WARNING,
                    reasons=(anomaly.kind.value,),
                    details=anomaly.details,
                    need=need.value if (need := ANOMALY_STATUS.get(anomaly.kind)) else None,
                )
            )
    combined = replace(result, reasons=tuple(reasons), tasks=tuple(tasks))
    return replace(combined, status=_most_urgent(combined))


def _urgency(status: PlantStatus) -> int:
    return PRIORITY.index(status) if status in PRIORITY else len(PRIORITY)


def _most_urgent(result: PlantResult, done: Container[str] = ()) -> PlantStatus:
    """The most urgent of the soil's state without a task and the needs of open tasks."""
    if result.status is PlantStatus.ARCHIVED:
        return result.status
    needs = [PlantStatus(t.need) for t in result.tasks if t.need is not None and t.key not in done]
    # On ties the base wins: "ok", "no data" and "no sensor" rank below every need.
    return min([result.base or result.status, *needs], key=_urgency)


def resolve(result: PlantResult, done: Container[str]) -> PlantResult:
    """Apply the checked-off tasks (``done``: task keys) to the status (D-092).

    A need sets the status only while its task is open; a checked-off task leaves its need in
    the reasons. With no open task the plant shows its base status (soil state without a task)
    and does not need attention.
    """
    if result.status is PlantStatus.ARCHIVED:
        return result
    closed = frozenset(t.key for t in result.tasks if t.key in done)
    return replace(result, status=_most_urgent(result, closed), done=closed)
