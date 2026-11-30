"""Everything the integration learns about one pot, from its hourly history (pure, no I/O).

Runs in an executor: detection, cycles, anchor, threshold and forecast for one plant. Waterings are
the union of recorded care events and new detections (minus the ones the user deleted); a detection
close to an existing watering event is the same watering.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum

from .anomalies import WateringRise, crossing
from .cycles import CYCLES_NEEDED, Cycle, build_cycles, since_reset, watering_threshold, wet_anchor
from .detection import Detection, DetectionParams, HourStat, detect
from .events import MERGE_WINDOW
from .forecast import FIT_WINDOW, Confidence, Forecast, forecast, slope_per_hour
from .limits import FALLBACK_CHECK_SOIL, SAFETY_FLOOR
from .profile import WateringStyle


class ForecastTarget(StrEnum):
    """What the forecast date means."""

    WATER = "water"  # calibrated: the watering threshold
    CHECK_SOIL = "check_soil"  # learning: the cautious level, "check the soil"


@dataclass(frozen=True, slots=True)
class PotModel:
    new_detections: tuple[Detection, ...] = field(default_factory=tuple)
    cycles_since_reset: int = 0
    anchor: float | None = None
    threshold: float | None = None  # only once calibrated (2 cycles since the last reset)
    cycle_start: datetime | None = None
    forecast: Forecast | None = None
    level: float | None = None  # dropout-robust level of the last hour
    last_reset: datetime | None = None
    forecast_target: ForecastTarget | None = None
    rate_per_day: float | None = None  # drying rate of the running cycle (last 72 h)
    shifts: tuple[datetime, ...] = ()  # level shifts (sensor moved)
    rises: tuple[WateringRise, ...] = ()  # detected waterings and their rise
    cycle_plateau: float | None = None
    crossed_at: datetime | None = None  # running cycle reached the threshold


def detection_id(plant_id: str, at: datetime) -> str:
    """Stable id of a detected watering, so a deleted detection is never added again."""
    return f"det-{plant_id}-{at.strftime('%Y%m%dT%H')}"


def analyze(
    plant_id: str,
    hours: Sequence[HourStat],
    now: datetime,
    *,
    style: WateringStyle,
    waterings: Iterable[datetime],
    known_ids: Iterable[str],
    resets: Iterable[datetime] = (),
    floor: float | None = None,
    manual: float | None = None,
    params: DetectionParams | None = None,
) -> PotModel:
    """Learn the pot from ``hours`` (chronological) and forecast from ``now``.

    The forecast aims at the level the status uses: a manual threshold, else the learned one,
    else (still learning) the cautious check-soil level, with low confidence.
    """
    if not hours:
        return PotModel()
    detection = detect(hours, params)
    recorded = sorted(waterings)
    known = set(known_ids)
    new = tuple(
        d
        for d in detection.waterings
        if detection_id(plant_id, d.at) not in known
        and not any(abs(d.at - w) <= MERGE_WINDOW for w in recorded)
    )
    starts = sorted([*recorded, *(d.at for d in new)])
    all_resets = sorted([*resets, *(s.at for s in detection.shifts)])
    cycles = build_cycles(hours, detection, resets=all_resets, waterings=starts)
    last_reset = all_resets[-1] if all_resets else None
    current_cycles = since_reset(cycles, all_resets)
    learned = [c for c in current_cycles if c.end is not None and c.plateau is not None]
    anchor = wet_anchor(learned)
    threshold = (
        watering_threshold(anchor, style, floor)
        if anchor is not None and len(learned) >= CYCLES_NEEDED
        else None
    )
    running = _running(cycles, last_reset)
    level = detection.levels[-1]
    lowest = SAFETY_FLOOR[style] if floor is None else floor
    if manual is not None:
        target = max(manual, lowest)
    elif threshold is not None:
        target = threshold
    else:
        target = max(FALLBACK_CHECK_SOIL[style], lowest)
    goal = ForecastTarget.WATER if threshold is not None else ForecastTarget.CHECK_SOIL
    prediction = None
    rate = None
    if running is not None:
        history = [c for c in current_cycles if c is not running]
        prediction = forecast(now, level, running, history, target)
        if prediction is not None and threshold is None:
            prediction = replace(prediction, confidence=Confidence.LOW)  # still learning
        # The last 72 h of data (not of the clock): a silent sensor keeps its last known rate.
        last_point = running.points[-1][0] if running.points else now
        recent = [p for p in running.points if last_point - FIT_WINDOW <= p[0] <= now]
        slope = slope_per_hour(recent)
        rate = round(-slope * 24, 2) if slope is not None and slope < 0 else None
    return PotModel(
        new_detections=new,
        cycles_since_reset=len(learned),
        anchor=anchor,
        threshold=threshold,
        cycle_start=running.start if running else None,
        forecast=prediction,
        level=level,
        last_reset=last_reset,
        forecast_target=goal if prediction is not None else None,
        rate_per_day=rate,
        shifts=tuple(s.at for s in detection.shifts),
        rises=tuple(WateringRise(d.at, d.rise) for d in detection.waterings),
        cycle_plateau=running.plateau if running else None,
        crossed_at=crossing(running.points, threshold)
        if running is not None and threshold is not None
        else None,
    )


def _running(cycles: Sequence[Cycle], last_reset: datetime | None) -> Cycle | None:
    if not cycles or cycles[-1].end is not None:
        return None
    running = cycles[-1]
    if last_reset is not None and running.start < last_reset:
        return None
    return running
