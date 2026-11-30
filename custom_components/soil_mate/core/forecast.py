"""Drying forecast: when will the soil reach the watering threshold (brief 6.4).

Two models share one interface so the backtest can compare them:

* ``baseline`` is the Pflanzenmonitor Plus method: the median, over the last three cycles of at
  least 24 h, of the time each needed to fall from today's level to the threshold, scaled by how
  fast the pot dries now compared with then (72 h before the same level, ratio capped at 3x).
* ``forecast`` (ours) blends the pot's drying profile from earlier cycles (recent cycles weigh more)
  with a fit on the running cycle; right after watering it relies on the profile, later on the
  running cycle. Past cycles watered before they reached the threshold still contribute: their
  last drying rate extends them.

Time is always passed in. Levels are the dropout-robust hourly levels from detection.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from statistics import median
from typing import Final

from .cycles import MIN_CYCLE, Cycle

HOUR_S: Final = 3600.0
FIT_WINDOW: Final = timedelta(hours=72)  # backtest: 24/48/72 h, 72 h fewest late tasks
RATE_WINDOW: Final = timedelta(hours=72)
MIN_RATE: Final = 0.02  # pp per hour; slower is treated as "not drying" (no forecast)
MAX_RATIO: Final = 3.0
PROFILE_HALF_LIFE_DAYS: Final = 30.0
CURRENT_FULL_WEIGHT: Final = timedelta(hours=72)
BASELINE_CYCLES: Final = 3
RELATIVE_SPREAD: Final = 0.35  # backtest: about 80 % of crossings fall inside the interval
HIGH_HORIZON_H: Final = 96.0  # backtest: errors grow quickly beyond about 4 days
UPPER_SKEW: Final = 2.0  # forecasts tend to be early (backtest bias), so the interval reaches later
SMOOTH: Final = 5  # hours in the rolling median used to find level crossings


class Confidence(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


@dataclass(frozen=True, slots=True)
class Forecast:
    due: datetime  # expected moment the threshold is reached
    earliest: datetime
    latest: datetime
    confidence: Confidence
    method: str
    rate_per_day: float  # current drying rate, pp/day


def smooth(points: Sequence[tuple[datetime, float]]) -> list[tuple[datetime, float]]:
    """Rolling median, so sensor flicker does not decide when a level was crossed."""
    half = SMOOTH // 2
    out = []
    for i, (at, _) in enumerate(points):
        window = [v for _, v in points[max(0, i - half) : i + half + 1]]
        out.append((at, median(window)))
    return out


def slope_per_hour(points: Sequence[tuple[datetime, float]]) -> float | None:
    """Theil-Sen slope (robust to the odd outlier), in pp per hour; negative when drying."""
    if len(points) < 6:
        return None
    slopes = [
        (b[1] - a[1]) / ((b[0] - a[0]).total_seconds() / HOUR_S)
        for i, a in enumerate(points)
        for b in points[i + 1 :]
        if b[0] > a[0]
    ]
    return median(slopes) if slopes else None


def first_below(points: Sequence[tuple[datetime, float]], level: float) -> datetime | None:
    for at, value in smooth(points):
        if value <= level:
            return at
    return None


def _drying_rate(points: Sequence[tuple[datetime, float]], until: datetime) -> float | None:
    """Positive drying rate (pp/h) over the window before ``until``."""
    window = [p for p in points if until - RATE_WINDOW <= p[0] <= until]
    slope = slope_per_hour(window)
    return -slope if slope is not None and -slope >= MIN_RATE else None


def _time_in_cycle(cycle: Cycle, high: float, low: float) -> tuple[float, float] | None:
    """Hours the cycle needed from ``high`` down to ``low`` and its rate at ``high``.

    A cycle watered before reaching ``low`` is extended with its last drying rate.
    """
    points = list(cycle.points)
    if not points:
        return None
    reached_high = first_below(points, high)
    if reached_high is None:
        return None
    rate_then = _drying_rate(points, reached_high) or _drying_rate(points, points[-1][0])
    if rate_then is None:
        return None
    reached_low = first_below([p for p in points if p[0] >= reached_high], low)
    if reached_low is not None:
        return (reached_low - reached_high).total_seconds() / HOUR_S, rate_then
    end_rate = _drying_rate(points, points[-1][0])
    if end_rate is None:
        return None
    last_level = smooth(points)[-1][1]
    hours_seen = (points[-1][0] - reached_high).total_seconds() / HOUR_S
    return hours_seen + max(0.0, last_level - low) / end_rate, rate_then


def _result(  # noqa: PLR0917 (private constructor helper)
    now: datetime,
    hours_left: float,
    spread: float,
    confidence: Confidence,
    method: str,
    rate: float,
) -> Forecast:
    due = now + timedelta(hours=max(0.0, hours_left))
    margin = timedelta(hours=max(1.0, spread))
    return Forecast(
        due,
        max(now, due - margin),
        due + margin * UPPER_SKEW,
        confidence,
        method,
        round(rate * 24, 2),
    )


def baseline(
    now: datetime, level: float, current: Cycle, history: Sequence[Cycle], threshold: float
) -> Forecast | None:
    """Pflanzenmonitor Plus: median time from today's level in the last 3 cycles, rate-scaled."""
    if level <= threshold:
        return _result(now, 0, 1, Confidence.HIGH, "baseline", 0)
    rate_now = _drying_rate(list(current.points), now)
    if rate_now is None:
        return None
    durations = []
    for cycle in [c for c in history if c.complete][-BASELINE_CYCLES:]:
        points = list(cycle.points)
        at_level = first_below(points, level)
        at_threshold = first_below(points, threshold)
        if at_level is None or at_threshold is None or at_threshold <= at_level:
            continue
        rate_then = _drying_rate(points, at_level)
        hours = (at_threshold - at_level).total_seconds() / HOUR_S
        if rate_then:
            ratio = min(MAX_RATIO, max(1 / MAX_RATIO, rate_then / rate_now))
            hours *= ratio
        durations.append(hours)
    if not durations:
        return None
    spread = (max(durations) - min(durations)) / 2 if len(durations) > 1 else 24.0
    return _result(now, median(durations), spread, Confidence.MEDIUM, "baseline", rate_now)


def forecast(
    now: datetime, level: float, current: Cycle, history: Sequence[Cycle], threshold: float
) -> Forecast | None:
    """Profile from earlier cycles blended with the running cycle's own fit."""
    if level <= threshold:
        return _result(now, 0, 1, Confidence.HIGH, "reached", 0)
    points = [p for p in current.points if p[0] <= now]
    fit = [p for p in points if p[0] >= now - FIT_WINDOW]
    slope = slope_per_hour(fit)
    current_rate = -slope if slope is not None and -slope >= MIN_RATE else None

    profile: list[tuple[float, float, float]] = []  # (hours, rate then, weight)
    for cycle in history:
        if cycle.end is None or cycle.end - cycle.start < MIN_CYCLE or cycle.start >= current.start:
            continue
        found = _time_in_cycle(cycle, level, threshold)
        if found is None:
            continue
        age_days = (now - cycle.start).total_seconds() / 86400
        weight = 0.5 ** (age_days / PROFILE_HALF_LIFE_DAYS)
        profile.append((found[0], found[1], weight))

    profile_hours: float | None = None
    spread = 48.0
    if profile:
        total = sum(w for _, _, w in profile)
        if current_rate is not None:
            # Scale each past cycle by how fast the pot dries now compared with then.
            scaled = [
                h * min(MAX_RATIO, max(1 / MAX_RATIO, r / current_rate)) for h, r, _ in profile
            ]
        else:
            scaled = [h for h, _, _ in profile]
        profile_hours = sum(h * w for h, (_, _, w) in zip(scaled, profile, strict=True)) / total
        if len(profile) > 1:
            var = sum(
                w * (h - profile_hours) ** 2 for h, (_, _, w) in zip(scaled, profile, strict=True)
            )
            spread = max(6.0, math.sqrt(var / total))
    current_hours = (level - threshold) / current_rate if current_rate else None

    if current_hours is None and profile_hours is None:
        return None
    seen = (now - points[0][0]) if points else timedelta(0)
    weight_current = min(1.0, seen / CURRENT_FULL_WEIGHT) if current_hours is not None else 0.0
    if profile_hours is None:
        weight_current = 1.0
    hours_left = weight_current * (current_hours or 0.0) + (1 - weight_current) * (
        profile_hours or 0.0
    )
    if profile_hours is not None and current_hours is not None:
        spread = max(spread, abs(current_hours - profile_hours) / 2)
    confidence = _confidence(len(profile), weight_current, spread, hours_left)
    # Errors grow with the horizon (backtest); the interval says so instead of looking precise.
    spread = max(spread, RELATIVE_SPREAD * hours_left)
    return _result(now, hours_left, spread, confidence, "profile+fit", current_rate or 0.0)


def _confidence(cycles: int, weight_current: float, spread: float, hours_left: float) -> Confidence:
    relative = spread / max(hours_left, 24.0)
    if cycles >= 3 and weight_current >= 0.5 and relative <= 0.25 and hours_left <= HIGH_HORIZON_H:
        return Confidence.HIGH
    if cycles >= 2 and relative <= 0.5:
        return Confidence.MEDIUM
    return Confidence.LOW
