"""Anomalies and sensor failure (brief 6.8).

Each anomaly has a severity (warning or critical) so automations can map it to notification levels,
can be switched off, and is reported once per change of state: its key names the episode (e.g. the
watering it concerns), and the HA layer announces a key only the first time it appears.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from statistics import median
from typing import Final

from .profile import Sensitivity


class AnomalyType(StrEnum):
    SENSOR_SILENT = "sensor_silent"
    SENSOR_MOVED = "sensor_moved"
    WET_TOO_LONG = "wet_too_long"
    WEAK_WATERING = "weak_watering"
    FORECAST_OFF = "forecast_off"
    LOW_BATTERY = "low_battery"


class AnomalySeverity(StrEnum):
    WARNING = "warning"
    CRITICAL = "critical"


@dataclass(frozen=True, slots=True)
class Anomaly:
    kind: AnomalyType
    severity: AnomalySeverity
    episode: str  # stable while the same problem lasts
    details: tuple[tuple[str, float], ...] = ()

    @property
    def key(self) -> str:
        return f"{self.kind.value}:{self.episode}"


SILENT_CRITICAL_FACTOR: Final = 3  # silent for 3 x the stale period: critical
MOVED_FOR: Final = timedelta(hours=48)
WET_DAYS: Final = {Sensitivity.HIGH: 7, Sensitivity.MEDIUM: 10, Sensitivity.LOW: 14}
WET_SHARE: Final = (
    0.95  # barely dried: still at 95 % of the cycle's plateau (fixtures: 0.9 flagged a slow pot)
)
WEAK_SHARE: Final = 0.5  # rise below half of the usual
WEAK_MIN_HISTORY: Final = 3
FORECAST_LEAD: Final = timedelta(hours=48)
FORECAST_TOLERANCE: Final = timedelta(hours=48)
BATTERY_LOW: Final = 10.0
BATTERY_CRITICAL: Final = 5.0


@dataclass(frozen=True, slots=True)
class WateringRise:
    at: datetime
    rise: float


@dataclass(frozen=True, slots=True)
class LoggedForecast:
    made_at: datetime
    due: datetime


@dataclass(frozen=True, slots=True)
class AnomalyInputs:
    now: datetime
    stale_after: timedelta
    last_report: datetime | None = None
    silent: bool = False
    shifts: tuple[datetime, ...] = ()
    sensitivity: Sensitivity = Sensitivity.MEDIUM
    cycle_start: datetime | None = None
    cycle_plateau: float | None = None
    level: float | None = None
    rises: tuple[WateringRise, ...] = ()  # detected waterings, oldest first
    forecasts: tuple[LoggedForecast, ...] = ()  # made during the running cycle
    crossed_at: datetime | None = None  # when the running cycle reached the threshold
    battery: float | None = None
    battery_low: float = BATTERY_LOW


def detect_anomalies(
    inputs: AnomalyInputs, enabled: frozenset[AnomalyType] | None = None
) -> list[Anomaly]:
    """All anomalies present now (enabled ones only)."""
    found = [
        a
        for a in (
            _silent(inputs),
            _moved(inputs),
            _wet(inputs),
            _weak(inputs),
            _forecast_off(inputs),
            _battery(inputs),
        )
        if a is not None
    ]
    return [a for a in found if enabled is None or a.kind in enabled]


def _silent(i: AnomalyInputs) -> Anomaly | None:
    if not i.silent:
        return None
    since = i.last_report
    critical = since is not None and i.now - since > i.stale_after * SILENT_CRITICAL_FACTOR
    hours = (i.now - since).total_seconds() / 3600 if since else 0.0
    return Anomaly(
        AnomalyType.SENSOR_SILENT,
        AnomalySeverity.CRITICAL if critical else AnomalySeverity.WARNING,
        since.isoformat(timespec="minutes") if since else "never",
        (("hours", round(hours)),),
    )


def _moved(i: AnomalyInputs) -> Anomaly | None:
    recent = [s for s in i.shifts if timedelta(0) <= i.now - s <= MOVED_FOR]
    if not recent:
        return None
    return Anomaly(
        AnomalyType.SENSOR_MOVED,
        AnomalySeverity.WARNING,
        recent[-1].isoformat(timespec="minutes"),
    )


def _wet(i: AnomalyInputs) -> Anomaly | None:
    if i.cycle_start is None or i.cycle_plateau is None or i.level is None:
        return None
    days = (i.now - i.cycle_start).total_seconds() / 86400
    limit = WET_DAYS[i.sensitivity]
    if days < limit or i.level < i.cycle_plateau * WET_SHARE:
        return None
    critical = days >= 2 * limit
    return Anomaly(
        AnomalyType.WET_TOO_LONG,
        AnomalySeverity.CRITICAL if critical else AnomalySeverity.WARNING,
        i.cycle_start.isoformat(timespec="minutes"),
        (("days", round(days)), ("limit", limit)),
    )


def _weak(i: AnomalyInputs) -> Anomaly | None:
    if len(i.rises) <= WEAK_MIN_HISTORY or i.cycle_start is None:
        return None
    last = i.rises[-1]
    if abs(last.at - i.cycle_start) > timedelta(hours=12):
        return None  # the running cycle did not start with a detected watering
    usual = median(r.rise for r in i.rises[:-1][-6:])
    if usual <= 0 or last.rise >= usual * WEAK_SHARE:
        return None
    return Anomaly(
        AnomalyType.WEAK_WATERING,
        AnomalySeverity.WARNING,
        last.at.isoformat(timespec="minutes"),
        (("rise", round(last.rise)), ("usual", round(usual))),
    )


def _forecast_off(i: AnomalyInputs) -> Anomaly | None:
    if i.crossed_at is None or not i.forecasts:
        return None
    early = [f for f in i.forecasts if i.crossed_at - f.made_at >= FORECAST_LEAD]
    if not early:
        return None
    made = max(early, key=lambda f: f.made_at)  # the latest forecast made 48 h ahead or more
    error = made.due - i.crossed_at
    if abs(error) <= FORECAST_TOLERANCE:
        return None
    return Anomaly(
        AnomalyType.FORECAST_OFF,
        AnomalySeverity.WARNING,
        i.crossed_at.isoformat(timespec="minutes"),
        (("hours", round(error.total_seconds() / 3600)),),
    )


def _battery(i: AnomalyInputs) -> Anomaly | None:
    if i.battery is None or i.battery >= i.battery_low:
        return None
    critical = i.battery < BATTERY_CRITICAL
    return Anomaly(
        AnomalyType.LOW_BATTERY,
        AnomalySeverity.CRITICAL if critical else AnomalySeverity.WARNING,
        "low",
        (("battery", round(i.battery)),),
    )


def estimated_level(
    last_level: float, last_at: datetime, now: datetime, rate_per_day: float | None
) -> float | None:
    """Moisture estimated from the last reading and the drying rate (sensor silent)."""
    if rate_per_day is None or rate_per_day <= 0:
        return None
    days = (now - last_at).total_seconds() / 86400
    return max(0.0, last_level - rate_per_day * days)


def crossing(points: Sequence[tuple[datetime, float]], threshold: float) -> datetime | None:
    """First time the (hourly) level was at or below the threshold."""
    return next((at for at, value in points if value <= threshold), None)
