"""Synthetic soil moisture curves with known ground truth (brief section 14).

A pot is simulated per minute: drying (exponential towards a dry floor, faster when warm), waterings
with a short spike and drainage to a plateau, top-ups, bottom watering (slow rise), integer sensor
steps with +-1 flicker, single dropout readings, data gaps, a moved sensor and overwatering. The
minutes are then aggregated to hourly mean/min/max like the recorder's long-term statistics.
Deterministic for a given seed.
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta

from custom_components.soil_mate.core.detection import HourStat

START = datetime(2026, 9, 1, tzinfo=UTC)


@dataclass(frozen=True, slots=True)
class Watering:
    at: datetime
    plateau: float  # level a few hours after drainage
    kind: str = "top"  # "top", "topup" (small), "bottom" (slow rise)


@dataclass(slots=True)
class Scenario:
    days: int = 60
    seed: int = 1
    dry_floor: float = 8.0  # level the pot tends to when never watered
    rate_per_day: float = 0.06  # exponential drying constant at 21 °C
    plateau: float = 40.0
    interval_days: float = 7.0
    trigger_level: float | None = None  # water when the level falls below this (else interval)
    dropouts_per_day: float = 2.0
    gaps: list[tuple[float, float]] = field(default_factory=list)  # (start day, hours)
    topups: list[float] = field(default_factory=list)  # days with a small top-up
    bottom: list[float] = field(default_factory=list)  # days with bottom watering
    moved_at: float | None = None  # day the sensor is reseated 15 pp lower
    temperature_amplitude: float = 3.0  # daily °C swing around 21 °C


@dataclass(frozen=True, slots=True)
class Curve:
    hours: list[HourStat]
    truth: list[Watering]
    minutes: list[tuple[datetime, float]]


def simulate(sc: Scenario) -> Curve:  # noqa: PLR0912 (one readable simulation loop)
    rng = random.Random(sc.seed)  # noqa: S311 (test data, not security)
    level = sc.plateau
    offset = 0.0
    truth: list[Watering] = []
    pending: list[tuple[int, float, str]] = []  # (minute, target plateau, kind)
    next_interval = sc.interval_days * 1440
    last_water = 0
    for day in sc.topups:
        pending.append((int(day * 1440), 0.0, "topup"))
    for day in sc.bottom:
        pending.append((int(day * 1440), 0.0, "bottom"))
    spike = 0.0
    soak: tuple[int, float] | None = None
    minutes: list[tuple[datetime, float]] = []
    gap_minutes = {
        m
        for start, hours in sc.gaps
        for m in range(int(start * 1440), int(start * 1440 + hours * 60))
    }
    for minute in range(sc.days * 1440):
        at = START + timedelta(minutes=minute)
        temp = 21 + sc.temperature_amplitude * math.sin(2 * math.pi * (minute / 1440 - 0.375))
        rate = sc.rate_per_day * (1 + 0.04 * (temp - 21)) / 1440
        level -= (level - sc.dry_floor) * rate
        due = (
            level < sc.trigger_level
            if sc.trigger_level is not None
            else minute - last_water >= next_interval
        )
        if due and minute - last_water > 1440:
            pending.append((minute, sc.plateau + rng.uniform(-6, 6), "top"))
            last_water = minute
            next_interval = (sc.interval_days + rng.uniform(-1, 1)) * 1440
        for item in [p for p in pending if p[0] == minute]:
            pending.remove(item)
            _, target, kind = item
            if kind == "top":
                spike = 45.0
                target = max(target, level + 12)  # a full watering always adds water
                level = target
            elif kind == "topup":
                target = level + 7
                level = target
            else:
                target = level + 20
                soak = (minute + 8 * 60, target)
            truth.append(Watering(at, target, kind))
        if soak:
            end, target = soak
            level += (target - level) / max(1, end - minute)
            if minute >= end:
                soak = None
        spike *= 0.97  # drains within a few hours
        if sc.moved_at is not None and minute == int(sc.moved_at * 1440):
            offset -= 15
        if minute in gap_minutes:
            continue
        reading = round(level + spike + offset + 0.3 * (temp - 21) + rng.choice((-0.6, 0, 0.6)))
        if rng.random() < sc.dropouts_per_day / 190:  # ~190 readings a day
            reading = rng.randint(0, 10)
        if minute % 8 == 0:  # MiFlora reports about every 7-8 minutes
            minutes.append((at, float(max(0, min(100, reading)))))
    return Curve(_hourly(minutes), truth, minutes)


def _hourly(minutes: list[tuple[datetime, float]]) -> list[HourStat]:
    buckets: dict[datetime, list[float]] = {}
    for at, value in minutes:
        buckets.setdefault(at.replace(minute=0, second=0, microsecond=0), []).append(value)
    return [
        HourStat(start, sum(vals) / len(vals), min(vals), max(vals))
        for start, vals in sorted(buckets.items())
    ]
