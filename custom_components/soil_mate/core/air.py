"""Air humidity and temperature against the species' range (brief 6.6).

Humidity is judged on averages, not on the current reading: the 7-day mean (with the 24-hour mean
reported alongside). Temperature is judged on the last 24 hours: a few hours below the minimum (a
draught from a window) or above the maximum (a radiator, strong sun) count, a single hour does not.
Advice is short and concrete; misting is mentioned only as a short-lived help.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from statistics import fmean
from typing import Final

from .detection import HourStat

HUMIDITY_WINDOW: Final = timedelta(days=7)
MIN_HUMIDITY_HOURS: Final = 72  # need 3 days of data before judging a 7-day mean
TEMPERATURE_WINDOW: Final = timedelta(hours=24)
TEMPERATURE_HOURS: Final = 2  # hours outside the range within 24 h before it counts
HUMIDITY_MARGIN: Final = 2.0  # pp below the minimum before warning (sensor accuracy)


class AirProblem(StrEnum):
    TOO_DRY = "air_too_dry"
    TOO_COLD = "too_cold"
    TOO_HOT = "too_hot"


@dataclass(frozen=True, slots=True)
class AirResult:
    humidity_7d: float | None = None
    humidity_24h: float | None = None
    temperature_low_24h: float | None = None
    temperature_high_24h: float | None = None
    problems: tuple[AirProblem, ...] = ()


def _window(hours: Sequence[HourStat], now: datetime, span: timedelta) -> list[HourStat]:
    return [h for h in hours if now - span <= h.start < now]


def evaluate_air(
    now: datetime,
    humidity: Sequence[HourStat],
    temperature: Sequence[HourStat],
    *,
    humidity_min: float,
    temperature_min: float,
    temperature_max: float,
) -> AirResult:
    """Averages and problems of the air around a plant; empty inputs give no problems."""
    problems: list[AirProblem] = []
    week = _window(humidity, now, HUMIDITY_WINDOW)
    day = _window(humidity, now, TEMPERATURE_WINDOW)
    humidity_7d = fmean(h.mean for h in week) if week else None
    humidity_24h = fmean(h.mean for h in day) if day else None
    if (
        humidity_7d is not None
        and len(week) >= MIN_HUMIDITY_HOURS
        and humidity_7d < humidity_min - HUMIDITY_MARGIN
    ):
        problems.append(AirProblem.TOO_DRY)

    temps = _window(temperature, now, TEMPERATURE_WINDOW)
    low = min((h.min for h in temps), default=None)
    high = max((h.max for h in temps), default=None)
    if sum(h.mean < temperature_min for h in temps) >= TEMPERATURE_HOURS:
        problems.append(AirProblem.TOO_COLD)
    if sum(h.mean > temperature_max for h in temps) >= TEMPERATURE_HOURS:
        problems.append(AirProblem.TOO_HOT)
    return AirResult(
        round(humidity_7d, 1) if humidity_7d is not None else None,
        round(humidity_24h, 1) if humidity_24h is not None else None,
        low,
        high,
        tuple(problems),
    )
