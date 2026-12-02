"""Fertilizer: how much is left in the soil, what the soil's conductivity says, and when to give it.

Brief 6.5, D-093. Two kinds, each used as fertilizer labels and extension guidance recommend:

* liquid: mixed into the watering water at the label's dose, only in the growing season and never
  on dried-out soil. Its task therefore joins the watering when it falls within a few days of it
  (``SYNC_DAYS``); a pot below its safety floor gets plain water first.
* long-acting sticks or granules: pushed into moist soil near the pot's edge and watered in; they
  release over their life and are replaced when spent.

The level is estimated from the recorded fertilizing: full when given, used up over the kind's
period (the liquid interval or the sticks' life), at half the pace in the rest period. Where the
pot's conductivity (EC) clearly showed the last fertilizing, EC also counts: the pot is compared
with itself at the same soil moisture before the fertilizing, since EC follows moisture and
differs 10-100 times between pots (D-079). EC never adds a task and never records an event: in the
owner's data it showed some fertilizings and missed others.
"""

from __future__ import annotations

import math
import statistics
from collections.abc import Container, Iterable, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from enum import StrEnum
from typing import Final, Protocol

from .routines import FertilizingMode
from .tasks import TaskCandidate, TaskType

LOW_BELOW: Final = 0.35  # "running low" below this share
EMPTY_BELOW: Final = 0.01  # "used up": the day the next fertilizing is due
REST_PACE: Final = 0.5  # plants use nutrients more slowly in their rest period
MAX_DAYS: Final = 400

SYNC_DAYS: Final = 7  # liquid fertilizer due within this many days joins the watering
WITH_FERTILIZER: Final = "with_fertilizer"  # reason on a water task that includes fertilizer
DRIED_OUT: Final = "below_safety_floor"  # water task reason: plain water first

# EC is compared at the same soil moisture (within this many points), as log ratios.
EC_MATCH_PP: Final = 1.5
EC_REFERENCE: Final = timedelta(days=21)  # the pot before the fertilizing
EC_SETTLE: Final = timedelta(days=1)  # the fertilizer spreads in the soil first
EC_RESPONSE: Final = timedelta(days=8)  # the response is read from day 1 to day 8
EC_CURRENT: Final = timedelta(hours=48)  # what the pot says now
EC_MIN_HOURS: Final = 24  # matched hours needed for the response (and the noise)
EC_MIN_CURRENT_HOURS: Final = 12
EC_MIN_MATCHES: Final = 3  # reference hours at the same moisture for one comparison
EC_MIN_LEVEL: Final = 50.0  # µS/cm: below, the reading is near the sensor's floor and jumps
EC_MIN_RESPONSE: Final = 0.12  # log ratio, about +13 %
EC_NOISE_FACTOR: Final = 2.0  # the response must also exceed twice the pot's own drift


class FertilizerLevel(StrEnum):
    OK = "ok"
    LOW = "low"
    EMPTY = "empty"
    UNKNOWN = "unknown"  # never fertilized since the plant was added


class EcUse(StrEnum):
    """Whether EC took part in the estimate, and why not."""

    USED = "used"
    NO_RESPONSE = "no_response"  # the last fertilizing did not show in this pot's EC
    LOW_EC = "low_ec"  # the pot's EC is near the sensor's floor
    WAITING = "waiting"  # too soon after the fertilizing, or too little history
    NO_SENSOR = "no_sensor"


class Hourly(Protocol):
    @property
    def start(self) -> datetime: ...
    @property
    def mean(self) -> float: ...


@dataclass(frozen=True, slots=True)
class EcEvidence:
    """What the pot's EC says about one fertilizing (computed in the executor)."""

    use: EcUse
    fertilized_at: datetime | None = None
    response: float | None = None  # log ratio over days 1-8 after it
    current: float | None = None  # log ratio over the last 48 h


@dataclass(frozen=True, slots=True)
class FertilizerState:
    level: FertilizerLevel
    fraction: float | None  # 0-1 for the bar
    days_left: int | None  # until it is used up, at today's pace
    resting: bool  # outside the season or in the rest period: no fertilizer needed now
    ec: EcUse
    ec_change: float | None = None  # % rise in EC now against before the fertilizing


def record_fraction(
    last: date, today: date, period_days: int, rest_months: Container[int]
) -> float:
    """Share left from the record alone: used up over ``period_days``, slower in the rest."""
    used = 0.0
    day = last
    while day < today and used < 1.0:
        used += (REST_PACE if day.month in rest_months else 1.0) / period_days
        day += timedelta(days=1)
    return max(0.0, 1.0 - used)


def days_until_empty(
    fraction: float, today: date, period_days: int, rest_months: Container[int]
) -> int:
    left = fraction
    day = today
    days = 0
    while left > EMPTY_BELOW and days < MAX_DAYS:
        left -= (REST_PACE if day.month in rest_months else 1.0) / period_days
        day += timedelta(days=1)
        days += 1
    return days


def level_of(fraction: float) -> FertilizerLevel:
    if fraction <= EMPTY_BELOW:
        return FertilizerLevel.EMPTY
    if fraction < LOW_BELOW:
        return FertilizerLevel.LOW
    return FertilizerLevel.OK


def fertilizer_state(
    *,
    mode: FertilizingMode,
    last_fertilized: datetime | None,
    today: date,
    period_days: int,
    allowed_months: Container[int],
    rest_months: Container[int],
    evidence: EcEvidence | None,
) -> FertilizerState | None:
    """The plant's fertilizer level, or None when fertilizing is off for it."""
    if mode is FertilizingMode.OFF or period_days <= 0:
        return None
    resting = today.month not in allowed_months
    if last_fertilized is None:
        unknown = evidence is None or evidence.use is EcUse.NO_SENSOR
        return FertilizerState(
            FertilizerLevel.UNKNOWN,
            None,
            None,
            resting,
            EcUse.NO_SENSOR if unknown else EcUse.WAITING,
        )
    fraction = record_fraction(last_fertilized.date(), today, period_days, rest_months)
    ec: EcUse = EcUse.NO_SENSOR if evidence is None else evidence.use
    change: float | None = None
    if evidence is not None and evidence.use is not EcUse.NO_SENSOR:
        if evidence.fertilized_at != last_fertilized:
            ec = EcUse.WAITING  # the evidence is about an older fertilizing
        elif evidence.use is EcUse.USED and evidence.current is not None and evidence.response:
            from_ec = min(1.0, max(0.0, evidence.current / evidence.response))
            fraction = (fraction + from_ec) / 2
            change = round((math.exp(evidence.current) - 1) * 100)
    return FertilizerState(
        level_of(fraction),
        round(fraction, 2),
        days_until_empty(fraction, today, period_days, rest_months),
        resting,
        ec,
        change,
    )


# ----- EC ---------------------------------------------------------------------------------------


def ec_evidence(
    moisture: Sequence[Hourly],
    conductivity: Sequence[Hourly],
    fertilized_at: datetime | None,
    now: datetime,
) -> EcEvidence:
    """Did the last fertilizing show in this pot's EC, and how much of it is left there now."""
    if not conductivity:
        return EcEvidence(EcUse.NO_SENSOR)
    if fertilized_at is None:
        return EcEvidence(EcUse.WAITING)
    soil = {h.start: h.mean for h in moisture}
    ec = {h.start: h.mean for h in conductivity if h.mean > 0 and h.start in soil}
    before = (fertilized_at - EC_REFERENCE, fertilized_at)
    reference = [v for t, v in ec.items() if before[0] <= t < before[1]]
    response = None
    if len(reference) >= EC_MIN_HOURS and statistics.median(reference) >= EC_MIN_LEVEL:
        window = (fertilized_at + EC_SETTLE, min(fertilized_at + EC_RESPONSE, now))
        response = ec_shift(soil, ec, before, window, EC_MIN_HOURS)
    if response is None:
        low = len(reference) >= EC_MIN_HOURS and statistics.median(reference) < EC_MIN_LEVEL
        return EcEvidence(EcUse.LOW_EC if low else EcUse.WAITING, fertilized_at)
    if response < _needed(soil, ec, fertilized_at):
        # Sticks release slowly: a missing response counts only after the whole week.
        waiting = now < fertilized_at + EC_RESPONSE
        return EcEvidence(EcUse.WAITING if waiting else EcUse.NO_RESPONSE, fertilized_at, response)
    current = ec_shift(soil, ec, before, (now - EC_CURRENT, now), EC_MIN_CURRENT_HOURS)
    return EcEvidence(EcUse.USED, fertilized_at, response, current)


def _needed(soil: dict[datetime, float], ec: dict[datetime, float], at: datetime) -> float:
    """The rise that counts: above the minimum and twice the pot's own drift without fertilizer
    (its last week before against the three weeks before that)."""
    drift = ec_shift(
        soil,
        ec,
        (at - EC_REFERENCE - EC_RESPONSE, at - EC_RESPONSE),
        (at - EC_RESPONSE + EC_SETTLE, at),
        EC_MIN_HOURS,
    )
    return max(EC_MIN_RESPONSE, EC_NOISE_FACTOR * abs(drift or 0.0))


def ec_shift(
    soil: dict[datetime, float],
    ec: dict[datetime, float],
    reference: tuple[datetime, datetime],
    window: tuple[datetime, datetime],
    min_hours: int,
) -> float | None:
    """Median log ratio of EC in ``window`` against ``reference`` hours at the same moisture."""
    ref = sorted((soil[t], math.log(v)) for t, v in ec.items() if reference[0] <= t < reference[1])
    if not ref:
        return None
    levels = [m for m, _ in ref]
    diffs: list[float] = []
    for t, value in ec.items():
        if not window[0] <= t < window[1]:
            continue
        lo = _bisect(levels, soil[t] - EC_MATCH_PP)
        hi = _bisect(levels, soil[t] + EC_MATCH_PP + 1e-9)
        if hi - lo >= EC_MIN_MATCHES:
            diffs.append(math.log(value) - statistics.median(v for _, v in ref[lo:hi]))
    return statistics.median(diffs) if len(diffs) >= min_hours else None


def _bisect(levels: list[float], value: float) -> int:
    lo, hi = 0, len(levels)
    while lo < hi:
        mid = (lo + hi) // 2
        if levels[mid] < value:
            lo = mid + 1
        else:
            hi = mid
    return lo


# ----- tasks ------------------------------------------------------------------------------------


def with_kind(tasks: Iterable[TaskCandidate], mode: FertilizingMode) -> list[TaskCandidate]:
    """Fertilizing tasks carry the kind, so the texts can follow its instructions."""
    return [
        replace(t, reasons=(*t.reasons, mode.value)) if t.task_type is TaskType.FERTILIZE else t
        for t in tasks
    ]


def sync_with_watering(
    tasks: Sequence[TaskCandidate],
    *,
    mode: FertilizingMode,
    due: date | None,
    today: date,
) -> tuple[TaskCandidate, ...]:
    """Liquid fertilizer goes with the watering water (brief 6.5).

    With a water task open: fertilizer due within ``SYNC_DAYS`` joins it ("water with fertilizer")
    and its own task goes; on dried-out soil the plant gets plain water first and the fertilizer
    waits for moist soil. Without a water task nothing changes: an overdue fertilizing is never
    held back, and one not yet due waits for its date or the next watering.
    """
    if mode is not FertilizingMode.LIQUID or due is None:
        return tuple(tasks)
    water = next((t for t in tasks if t.task_type is TaskType.WATER), None)
    if water is None:
        return tuple(tasks)
    rest = [t for t in tasks if t.task_type is not TaskType.FERTILIZE]
    if DRIED_OUT in water.reasons:
        return tuple(rest)
    if due > today + timedelta(days=SYNC_DAYS):
        return tuple(tasks)
    joined = replace(water, reasons=(*water.reasons, WITH_FERTILIZER))
    return tuple(joined if t is water else t for t in rest)
