"""Plants without a soil sensor: when to check the soil (decision D-047).

Such a plant never gets "water", only "check the soil". The first date is a cautious estimate: the
species' base drying time (library), longer in its rest period, scaled by optional pot data, and
biased early. The pot then learns only from explicit answers to a check:

* "dry, watered": the soil was dry; the drying time lies between the last "still moist" answer of
  the cycle (or the watering) and this answer;
* "still moist": brings the next check closer.

A watering, or a checked-off task, without an answer starts a new cycle but teaches nothing,
because watering dates reflect habits (two carers, forgetting), which the brief forbids learning.
The pot keeps one factor relative to the base estimate (median of recent cycles, bounded step,
deterministic), so it carries over between seasons.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from statistics import median
from typing import Final

from .profile import WateringStyle

# Pot multipliers on the drying time; coarse on purpose and documented in the README.
MATERIAL: Final = {"plastic": 1.0, "glazed": 1.0, "terracotta": 0.75, "self_watering": 1.8}
SUBSTRATE: Final = {"standard": 1.0, "airy": 0.8, "cactus": 0.8, "peat": 1.25}
LIGHT: Final = {"low": 1.3, "medium": 1.0, "bright": 0.8}
REFERENCE_DIAMETER_CM: Final = 15.0
REFERENCE_HEIGHT_CM: Final = 14.0
SIZE_LIMITS: Final = (0.5, 2.0)
REST_FACTOR: Final = 1.5  # drying slows in the rest period
# A check too early costs a touch, too late a dry plant: the less the pot has taught us, the
# earlier the first check of a cycle (backtest D-047: by learned cycles 0, 1, 2+).
EARLY_BIAS: Final = (0.5, 0.65, 0.8)
MOIST_RECHECK: Final = 0.2  # after "still moist": check again after this share of the estimate
MIN_RECHECK: Final = timedelta(days=1)
FACTOR_LIMITS: Final = (0.3, 3.0)
FACTOR_STEP: Final = 0.3  # a cycle may move the factor by at most 30 %
FACTOR_CYCLES: Final = 5
CONFIDENT_CYCLES: Final = 2  # same as calibrating a pot with a sensor


class CheckAnswer(StrEnum):
    DRY = "dry"  # dry, watered
    MOIST = "moist"  # still moist
    DONE = "done"  # task checked off or watered without an answer: new cycle, nothing learned


@dataclass(frozen=True, slots=True)
class Check:
    at: datetime
    answer: CheckAnswer
    # The soil sensor's reading at the answer (pots with a sensor, D-098); None without one.
    moisture: float | None = None


@dataclass(frozen=True, slots=True)
class Pot:
    """Optional pot data; ``None`` means unknown (factor 1)."""

    diameter_cm: float | None = None
    height_cm: float | None = None
    material: str | None = None
    substrate: str | None = None
    light: str | None = None

    def factor(self) -> float:
        size = ((self.diameter_cm or REFERENCE_DIAMETER_CM) / REFERENCE_DIAMETER_CM) * (
            (self.height_cm or REFERENCE_HEIGHT_CM) / REFERENCE_HEIGHT_CM
        )
        size = min(max(float(size) ** 0.5, SIZE_LIMITS[0]), SIZE_LIMITS[1])
        return float(
            size
            * MATERIAL.get(self.material or "", 1.0)
            * SUBSTRATE.get(self.substrate or "", 1.0)
            * LIGHT.get(self.light or "", 1.0)
        )


@dataclass(frozen=True, slots=True)
class Species:
    base_days: float
    style: WateringStyle
    rest_months: frozenset[int] = frozenset()
    slower_in_rest: bool = True


def expected_days(species: Species, pot: Pot, month: int) -> float:
    """Days from watering to "dry" for this species and pot, before the pot's own factor."""
    days = species.base_days * pot.factor()
    if species.slower_in_rest and month in species.rest_months:
        days *= REST_FACTOR
    return days


@dataclass(frozen=True, slots=True)
class Cycle:
    start: datetime
    checks: tuple[Check, ...]  # answers during this cycle, in order

    @property
    def dry_at(self) -> datetime | None:
        return next((c.at for c in self.checks if c.answer is CheckAnswer.DRY), None)

    @property
    def last_moist(self) -> datetime | None:
        moist = [c.at for c in self.checks if c.answer is CheckAnswer.MOIST]
        dry = self.dry_at
        moist = [m for m in moist if dry is None or m < dry]
        return moist[-1] if moist else None


def cycles(waterings: Iterable[datetime], checks: Iterable[Check], since: datetime) -> list[Cycle]:
    """Cycles start at each watering and at each answer that ends one ("dry" or "done")."""
    ordered = sorted(checks, key=lambda c: c.at)
    starts = sorted(
        {
            since,
            *(w for w in waterings if w >= since),
            *(c.at for c in ordered if c.answer is not CheckAnswer.MOIST and c.at >= since),
        }
    )
    result: list[Cycle] = []
    for n, start in enumerate(starts):
        end = starts[n + 1] if n + 1 < len(starts) else None
        inside = tuple(c for c in ordered if start < c.at and (end is None or c.at <= end))
        result.append(Cycle(start, inside))
    return result


def pot_factor(history: Sequence[Cycle], species: Species, pot: Pot) -> tuple[float, int]:
    """The pot's learned factor and how many cycles taught it (only cycles answered "dry")."""
    factor = 1.0
    ratios: list[float] = []
    for cycle in history:
        dry = cycle.dry_at
        if dry is None:
            continue
        low = cycle.last_moist or cycle.start
        observed = ((low - cycle.start) + (dry - cycle.start)).total_seconds() / 2 / 86400
        expected = expected_days(species, pot, cycle.start.month)
        if observed <= 0 or expected <= 0:
            continue
        ratios.append(observed / expected)
        target = median(ratios[-FACTOR_CYCLES:])
        stepped = min(max(target, factor * (1 - FACTOR_STEP)), factor * (1 + FACTOR_STEP))
        factor = min(max(stepped, FACTOR_LIMITS[0]), FACTOR_LIMITS[1])
    return factor, len(ratios)


@dataclass(frozen=True, slots=True)
class NextCheck:
    due: datetime
    earliest: datetime
    latest: datetime
    learned_cycles: int
    occurrence: str  # stable per cycle and answer, for the task key


def next_check(
    waterings: Iterable[datetime],
    checks: Iterable[Check],
    since: datetime,
    species: Species,
    pot: Pot,
) -> NextCheck:
    """When to check the soil next."""
    all_cycles = cycles(waterings, checks, since)
    current = all_cycles[-1]
    factor, learned = pot_factor(all_cycles[:-1], species, pot)
    days = expected_days(species, pot, current.start.month) * factor
    bias = EARLY_BIAS[min(learned, len(EARLY_BIAS) - 1)]
    due = current.start + timedelta(days=days * bias)
    moist = [c for c in current.checks if c.answer is CheckAnswer.MOIST]
    if moist:
        due = max(due, moist[-1].at + max(MIN_RECHECK, timedelta(days=days * MOIST_RECHECK)))
    spread = timedelta(days=days * (0.25 if learned >= CONFIDENT_CYCLES else 0.5))
    occurrence = f"{current.start.isoformat(timespec='minutes')}-{len(moist)}"
    return NextCheck(due, max(current.start, due - spread), due + spread, learned, occurrence)


DRY_MEANS: Final = {
    WateringStyle.KEEP_MOIST: "keep_moist",
    WateringStyle.TOP_DRY: "top_dry",
    WateringStyle.MOSTLY_DRY: "mostly_dry",
}
