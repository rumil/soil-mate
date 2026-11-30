"""Watering detection on hourly soil moisture statistics (brief section 6.3).

Input is what the recorder keeps for months: hourly mean, min and max. Starting point is the rule of
Pflanzenmonitor Plus (an hour is a rise when its maximum is X pp above the lowest of the previous
three hours, rises within 12 h are one event, gaps are not compared, a spike must be confirmed by
the following hours). Our data adds two problems handled here:

* Single dropout readings (0-18 %) between normal ones drag the hourly mean and minimum down. The
  hourly *level* therefore uses the maximum when an hour looks like normal readings plus dropouts.
* Slow rises (bottom watering, slow soaking) never show a single large hourly step; a sliding window
  catches them.

Detection is calibrated per pot only through its parameters; it never changes care recommendations.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Final

HOUR: Final = timedelta(hours=1)


@dataclass(frozen=True, slots=True)
class HourStat:
    """One hour of a moisture sensor, from long-term statistics or aggregated raw states."""

    start: datetime
    mean: float
    min: float
    max: float


@dataclass(frozen=True, slots=True)
class DetectionParams:
    """Tunable thresholds (per plant calibration may change them, never care advice)."""

    rise: float = 8.0  # pp of hourly maximum above the baseline
    confirm: float = 4.0  # pp the two following hours must stay above the baseline
    lookback: int = 3  # hours in the baseline window
    merge: timedelta = timedelta(hours=12)  # rises closer than this are one watering
    slow_window: int = 12  # hours over which a slow rise may build up
    dropout_spread: float = 8.0  # max - min of an hour that may contain dropouts
    dropout_match: float = 3.0  # max within this of the previous level: dropouts, not a rise
    shift_drop: float = 10.0  # sustained fall within one hour: sensor moved or reseated
    shift_hold: int = 3  # hours the lower level must hold to count as a shift
    max_gap: timedelta = timedelta(hours=48)  # a rise across a longer gap is not attributed


@dataclass(frozen=True, slots=True)
class Detection:
    """A detected watering. ``at`` is the start of the hour with the rise."""

    at: datetime
    before: float
    peak: float
    after: float
    slow: bool = False
    across_gap: bool = False  # the rise happened while the sensor sent no data

    @property
    def rise(self) -> float:
        return self.after - self.before


@dataclass(frozen=True, slots=True)
class LevelShift:
    """An abrupt sustained fall that is not drying (sensor moved, reseated or pot changed)."""

    at: datetime
    before: float
    after: float


@dataclass(frozen=True, slots=True)
class DetectionResult:
    levels: tuple[float, ...]
    waterings: tuple[Detection, ...] = field(default_factory=tuple)
    shifts: tuple[LevelShift, ...] = field(default_factory=tuple)


def robust_levels(hours: Sequence[HourStat], params: DetectionParams | None = None) -> list[float]:
    """Hourly level with dropout readings ignored.

    An hour whose maximum continues the previous level while its minimum (and so its mean) fell
    far below is read as normal readings plus dropouts: its level is the maximum less half a step.
    """
    p = params or DetectionParams()
    levels: list[float] = []
    for i, hour in enumerate(hours):
        previous = levels[-1] if levels and _contiguous(hours, i - 1, i) else hour.mean
        dropouts = (
            hour.max - hour.min >= p.dropout_spread
            and abs(hour.max - previous) <= p.dropout_match
            and hour.max - hour.mean >= 2.0
        )
        levels.append(hour.max - 0.5 if dropouts else hour.mean)
    return levels


def detect(hours: Sequence[HourStat], params: DetectionParams | None = None) -> DetectionResult:
    """Waterings and level shifts in a chronologically sorted hourly series."""
    p = params or DetectionParams()
    levels = robust_levels(hours, p)
    candidates: list[Detection] = []
    last_rise = -1  # index of the last candidate; a slow window never reaches back past it
    for i in range(p.lookback, len(hours)):
        if not _contiguous(hours, i - p.lookback, i):
            gap_rise = _rise_across_gap(hours, levels, i, p)
            if gap_rise is not None:
                candidates.append(gap_rise)
                last_rise = i
            continue
        base = min(levels[i - p.lookback : i])
        after = _confirmed_level(hours, levels, i)
        if after is None:
            continue
        if hours[i].max - base >= p.rise and after - base >= p.confirm:
            candidates.append(Detection(hours[i].start, base, hours[i].max, after))
            last_rise = i
            continue
        # Slow rise: the level climbed by `rise` over the window without one big hourly step.
        start = max(0, i - p.slow_window, last_rise + 1)
        if i - start > p.lookback and _contiguous(hours, start, i):
            window_base = min(levels[start : i - p.lookback + 1])
            if after - window_base >= p.rise and levels[i] - window_base >= p.rise:
                candidates.append(
                    Detection(hours[i].start, window_base, hours[i].max, after, slow=True)
                )
                last_rise = i
    waterings = _merge(candidates, p.merge)
    shifts = _shifts(hours, levels, waterings, p)
    return DetectionResult(tuple(levels), tuple(waterings), tuple(shifts))


def _contiguous(hours: Sequence[HourStat], first: int, last: int) -> bool:
    if first < 0 or last >= len(hours):
        return False
    return all(hours[k + 1].start - hours[k].start == HOUR for k in range(first, last))


def _rise_across_gap(
    hours: Sequence[HourStat], levels: Sequence[float], i: int, p: DetectionParams
) -> Detection | None:
    """Soil does not get wetter by itself: a clearly higher level after a short gap is a watering."""
    gap = hours[i].start - hours[i - 1].start
    if gap <= HOUR or gap > p.max_gap or not _contiguous(hours, i - p.lookback, i - 1):
        return None
    base = min(levels[i - p.lookback : i])
    after = _confirmed_level(hours, levels, i)
    if after is None or levels[i] - base < p.rise or after - base < p.rise:
        return None
    return Detection(hours[i].start, base, hours[i].max, after, across_gap=True)


def _confirmed_level(hours: Sequence[HourStat], levels: Sequence[float], i: int) -> float | None:
    """Lowest level of the two hours after ``i`` (one when only one exists yet)."""
    following = [k for k in (i + 1, i + 2) if k < len(hours) and _contiguous(hours, i, k)]
    if not following:
        return None
    return min(levels[k] for k in following)


def _merge(candidates: Sequence[Detection], window: timedelta) -> list[Detection]:
    """Rises within ``window`` of the first are one watering (top-ups, steps while soaking)."""
    merged: list[Detection] = []
    for item in candidates:
        if merged and item.at - merged[-1].at < window:
            first = merged[-1]
            merged[-1] = Detection(
                first.at,
                first.before,
                max(first.peak, item.peak),
                max(first.after, item.after),
                first.slow and item.slow,
                first.across_gap,
            )
            continue
        merged.append(item)
    return merged


def _shifts(
    hours: Sequence[HourStat],
    levels: Sequence[float],
    waterings: Sequence[Detection],
    p: DetectionParams,
) -> list[LevelShift]:
    """Falls of ``shift_drop`` within an hour that hold, outside the drainage after a watering."""
    shifts: list[LevelShift] = []
    for i in range(1, len(hours) - p.shift_hold + 1):
        if not _contiguous(hours, i - 1, i + p.shift_hold - 1):
            continue
        if any(timedelta(0) <= hours[i].start - w.at <= p.merge for w in waterings):
            continue  # drainage right after watering falls fast and is expected
        held = max(levels[i : i + p.shift_hold])
        if levels[i - 1] - held >= p.shift_drop:
            if shifts and hours[i].start - shifts[-1].at < p.merge:
                continue
            shifts.append(LevelShift(hours[i].start, levels[i - 1], held))
    return shifts
