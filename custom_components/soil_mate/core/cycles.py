"""Drying cycles between waterings, and the pot's wet anchor and watering threshold (brief 6.2).

A cycle starts at a watering and ends at the next one, at a level shift (sensor moved) or at a reset
(repotting, sensor change). Per cycle we keep the post-drainage plateau and the hourly levels after
drainage, which the forecast uses as the pot's drying profile.

The threshold is ``anchor x factor(watering style)``, bounded per style. The anchor (typical
post-drainage level) comes from sensor and substrate physics and may be learned; the dry level is
never learned from history, because it reflects past habits.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from statistics import median
from typing import Final

from .detection import DetectionResult, HourStat
from .profile import WateringStyle
from .status import SAFETY_FLOOR

PLATEAU_FROM: Final = timedelta(hours=4)  # drainage and levelling
PLATEAU_TO: Final = timedelta(hours=12)
PLATEAU_MIN_HOURS: Final = 4
DRAINAGE: Final = timedelta(hours=12)  # skipped by the drying profile
MIN_CYCLE: Final = timedelta(hours=24)  # shorter cycles are top-ups, not drying information
CYCLES_NEEDED: Final = 2

# Threshold = anchor x factor; see docs/decisions.md D-036 for the reasoning and backtest.
FACTOR: Final = {
    WateringStyle.KEEP_MOIST: 0.65,
    WateringStyle.TOP_DRY: 0.5,
    WateringStyle.MOSTLY_DRY: 0.3,
}
CEILING: Final = {
    WateringStyle.KEEP_MOIST: 35.0,
    WateringStyle.TOP_DRY: 30.0,
    WateringStyle.MOSTLY_DRY: 20.0,
}
ANCHOR_PERCENTILE: Final = 0.75
ANCHOR_CYCLES: Final = 6


@dataclass(frozen=True, slots=True)
class Cycle:
    start: datetime
    end: datetime | None  # None while running
    before: float  # level just before the watering
    plateau: float | None
    points: tuple[tuple[datetime, float], ...]  # levels after drainage, hourly

    @property
    def duration(self) -> timedelta | None:
        return self.end - self.start if self.end else None

    @property
    def complete(self) -> bool:
        return self.end is not None and self.end - self.start >= MIN_CYCLE


def build_cycles(
    hours: Sequence[HourStat],
    detection: DetectionResult,
    resets: Iterable[datetime] = (),
    waterings: Iterable[datetime] | None = None,
) -> list[Cycle]:
    """Cycles from detected (or given, e.g. confirmed) waterings; shifts and resets end a cycle."""
    starts = sorted(waterings) if waterings is not None else [w.at for w in detection.waterings]
    before = {w.at: w.before for w in detection.waterings}
    breaks = sorted([*(s.at for s in detection.shifts), *resets])
    levels = detection.levels
    cycles: list[Cycle] = []
    for n, start in enumerate(starts):
        nexts = [t for t in (*starts[n + 1 :], *breaks) if t > start]
        end = min(nexts) if nexts else None
        window = [
            (h.start, levels[k])
            for k, h in enumerate(hours)
            if h.start > start and (end is None or h.start < end)
        ]
        plateau_vals = [lvl for at, lvl in window if PLATEAU_FROM <= at - start <= PLATEAU_TO]
        plateau = median(plateau_vals) if len(plateau_vals) >= PLATEAU_MIN_HOURS else None
        points = tuple((at, lvl) for at, lvl in window if at - start >= DRAINAGE)
        prior = [lvl for k, h in enumerate(hours) if h.start < start for lvl in (levels[k],)]
        cycles.append(
            Cycle(start, end, before.get(start, prior[-1] if prior else 0.0), plateau, points)
        )
    return cycles


def since_reset(cycles: Sequence[Cycle], resets: Iterable[datetime]) -> list[Cycle]:
    """Cycles after the latest reset (repotting, sensor change, level shift)."""
    last = max(resets, default=None)
    return [c for c in cycles if last is None or c.start >= last]


def wet_anchor(cycles: Sequence[Cycle]) -> float | None:
    """High percentile of recent plateaus, so a light watering does not lower the threshold."""
    plateaus = sorted(c.plateau for c in cycles[-ANCHOR_CYCLES:] if c.plateau is not None)
    if len(plateaus) < CYCLES_NEEDED:
        return None
    rank = ANCHOR_PERCENTILE * (len(plateaus) - 1)
    low = int(rank)
    high = min(low + 1, len(plateaus) - 1)
    return plateaus[low] + (plateaus[high] - plateaus[low]) * (rank - low)


def watering_threshold(anchor: float, style: WateringStyle, floor: float | None = None) -> float:
    """Anchor x factor, never below the safety floor and never above the ceiling."""
    low = SAFETY_FLOOR[style] if floor is None else floor
    return min(max(anchor * FACTOR[style], low), max(CEILING[style], low))
