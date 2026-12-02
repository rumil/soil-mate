"""Anomalies of the plant's care (brief 6.8): soil wet for too long, a weak watering.

Whether the sensor itself works is the user's business (D-069): there are no sensor anomalies.

Each anomaly has a severity (warning or critical) so automations can map it to notification levels,
can be switched off, and is reported once per change of state: its key names the episode (e.g. the
watering it concerns), and the HA layer announces a key only the first time it appears.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta
from enum import StrEnum
from statistics import median
from typing import Final

from .profile import Sensitivity


class AnomalyType(StrEnum):
    WET_TOO_LONG = "wet_too_long"
    WEAK_WATERING = "weak_watering"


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


WET_DAYS: Final = {Sensitivity.HIGH: 7, Sensitivity.MEDIUM: 10, Sensitivity.LOW: 14}
WET_SHARE: Final = (
    0.95  # barely dried: still at 95 % of the cycle's plateau (fixtures: 0.9 flagged a slow pot)
)
WEAK_SHARE: Final = 0.5  # rise below half of the usual
WEAK_MIN_HISTORY: Final = 3


@dataclass(frozen=True, slots=True)
class WateringRise:
    at: datetime
    rise: float


@dataclass(frozen=True, slots=True)
class AnomalyInputs:
    now: datetime
    sensitivity: Sensitivity = Sensitivity.MEDIUM
    cycle_start: datetime | None = None
    cycle_plateau: float | None = None
    level: float | None = None
    rises: tuple[WateringRise, ...] = ()  # detected waterings, oldest first


def detect_anomalies(
    inputs: AnomalyInputs, enabled: frozenset[AnomalyType] | None = None
) -> list[Anomaly]:
    """All anomalies present now (enabled ones only)."""
    found = [a for a in (_wet(inputs), _weak(inputs)) if a is not None]
    return [a for a in found if enabled is None or a.kind in enabled]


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
