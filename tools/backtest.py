"""Backtest of the drying forecast and thresholds on the committed real fixtures (brief 6.4, 13).

    uv run python -m tools.backtest            # report for both models
    uv run python -m tools.backtest --json     # machine-readable

For every complete cycle a target level is chosen that the cycle really reached: the pot's
watering threshold when the soil got that dry, otherwise a level just above the lowest level of the
cycle (most pots were watered before the threshold). Forecasts are made every 6 hours from the end
of drainage; only those made at least 48 h before the real crossing are scored (criterion of
section 13). Error = predicted - actual: positive means the task would come late.

Waterings come from the confirmed reference set when it exists, otherwise from detection.
"""

from __future__ import annotations

import json
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from statistics import median
from typing import Any

from custom_components.soil_mate.core.cycles import (
    Cycle,
    build_cycles,
    since_reset,
    watering_threshold,
    wet_anchor,
)
from custom_components.soil_mate.core.detection import detect
from custom_components.soil_mate.core.forecast import Forecast, baseline, first_below, forecast
from custom_components.soil_mate.knowledge.library import Library
from custom_components.soil_mate.knowledge.resolver import plant_profile
from tools.reference import REAL, REFERENCE, load_hours

SPECIES = {
    "Pilea peperomioides": "pilea_peperomioides",
    "Dracaena fragrans": "dracaena_fragrans",
    "Ficus lyrata": "ficus_lyrata",
    "Anthurium andraeanum": "anthurium_andraeanum",
    "Philodendron hederaceum": "philodendron_hederaceum",
    "Spathiphyllum": "spathiphyllum",
}
STEP = timedelta(hours=6)
HORIZON = timedelta(hours=48)
TARGET_MARGIN = 1.5  # pp above the cycle minimum, so the target was surely reached

Model = Callable[[Any, float, Cycle, Sequence[Cycle], float], Forecast | None]


NEAR = timedelta(hours=72)  # forecasts that decide the "water soon" task


@dataclass
class Score:
    errors: list[float]  # hours, predicted - actual
    horizons: list[float] = field(default_factory=list)  # hours from forecast to real crossing
    covered: list[bool] = field(default_factory=list)  # actual inside [earliest, latest]
    missing: int = 0  # forecast points where the model gave nothing

    def add(self, error: float, horizon: float, covered: bool) -> None:
        self.errors.append(error)
        self.horizons.append(horizon)
        self.covered.append(covered)

    def extend(self, other: Score) -> None:
        self.errors += other.errors
        self.horizons += other.horizons
        self.covered += other.covered
        self.missing += other.missing

    def summary(self) -> dict[str, Any]:
        near = [
            e
            for e, h in zip(self.errors, self.horizons, strict=True)
            if h < NEAR.total_seconds() / 3600
        ]
        return {
            "all": _stats(self.errors) | {"missing": self.missing},
            "near": _stats(near),
            "interval_coverage": round(sum(self.covered) / len(self.covered), 2)
            if self.covered
            else None,
        }


def _stats(errors: list[float]) -> dict[str, Any]:
    if not errors:
        return {"n": 0}
    abs_sorted = sorted(abs(e) for e in errors)
    p90 = abs_sorted[min(len(abs_sorted) - 1, int(0.9 * len(abs_sorted)))]
    return {
        "n": len(errors),
        "median_abs_h": round(median(abs_sorted), 1),
        "p90_abs_h": round(p90, 1),
        "late_over_24h": round(sum(e > 24 for e in errors) / len(errors), 3),
        "bias_h": round(median(errors), 1),
        "passes": median(abs_sorted) <= 24
        and p90 <= 48
        and sum(e > 24 for e in errors) / len(errors) <= 0.10,
    }


def confirmed_waterings(label: str) -> list[Any] | None:
    path = REFERENCE / "waterings.json"
    if not path.exists():
        return None
    data = json.loads(path.read_text(encoding="utf-8"))
    return [datetime.fromtimestamp(t, UTC) for t in data["waterings"].get(label, [])]


def run() -> dict[str, Any]:
    library = Library.load()
    models: dict[str, Model] = {"baseline": baseline, "ours": forecast}
    totals = {name: Score([]) for name in models}
    plants: dict[str, Any] = {}
    for path in sorted(REAL.glob("plant_*.json")):
        data, hours = load_hours(path)
        label = data["label"]
        profile = plant_profile(
            library, species_id=SPECIES[data["species"]], scientific_name=None, overrides={}
        )
        detection = detect(hours)
        cycles = build_cycles(hours, detection, waterings=confirmed_waterings(label))
        resets = [s.at for s in detection.shifts]
        per_model = {name: Score([]) for name in models}
        targets = {"threshold": 0, "cycle_minimum": 0}
        for n, cycle in enumerate(cycles):
            if not cycle.complete or not cycle.points:
                continue
            history = since_reset(cycles[:n], resets)
            anchor = wet_anchor(history)
            threshold = (
                watering_threshold(anchor, profile.watering_style) if anchor is not None else None
            )
            lowest = min(v for _, v in cycle.points[-6:])
            if threshold is not None and first_below(list(cycle.points), threshold):
                target, kind = threshold, "threshold"
            else:
                target, kind = lowest + TARGET_MARGIN, "cycle_minimum"
            actual = first_below(list(cycle.points), target)
            if actual is None:
                continue
            targets[kind] += 1
            at = cycle.points[0][0]
            while actual - at >= HORIZON:
                level = next(v for t, v in reversed(cycle.points) if t <= at)
                running = Cycle(cycle.start, None, cycle.before, cycle.plateau, cycle.points)
                for name, model in models.items():
                    result = model(at, level, running, history, target)
                    if result is None:
                        per_model[name].missing += 1
                        continue
                    error = (result.due - actual).total_seconds() / 3600
                    horizon = (actual - at).total_seconds() / 3600
                    per_model[name].add(error, horizon, result.earliest <= actual <= result.latest)
                at += STEP
        for name, score in per_model.items():
            totals[name].extend(score)
        plants[label] = {
            "species": data["species"],
            "targets": targets,
            **{name: score.summary() for name, score in per_model.items()},
        }
    return {"plants": plants, "total": {name: s.summary() for name, s in totals.items()}}


def _table(report: dict[str, Any]) -> str:
    lines = [
        "| Plant | Model | Window | Forecasts | Median abs (h) | P90 abs (h) | Late > 24 h | Bias (h) | Passes |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    rows = [*report["plants"].items(), ("**all**", report["total"])]
    for label, item in rows:
        for name in ("baseline", "ours"):
            for window, title in (("near", "48-72 h"), ("all", ">= 48 h")):
                s = item[name][window]
                extra = f" (+{s['missing']} none)" if window == "all" and s.get("missing") else ""
                if not s.get("n"):
                    lines.append(f"| {label} | {name} | {title} | 0{extra} | - | - | - | - | - |")
                    continue
                lines.append(
                    f"| {label} | {name} | {title} | {s['n']}{extra} | {s['median_abs_h']} "
                    f"| {s['p90_abs_h']} | {s['late_over_24h']:.0%} | {s['bias_h']} "
                    f"| {'yes' if s['passes'] else 'no'} |"
                )
    total = report["total"]
    lines += [
        "",
        "Interval coverage (actual crossing inside the forecast interval): "
        + ", ".join(f"{n} {total[n]['interval_coverage']:.0%}" for n in ("baseline", "ours")),
    ]
    return "\n".join(lines)


def main(argv: list[str]) -> int:
    report = run()
    if "--json" in argv:
        print(json.dumps(report, indent=1))
    else:
        print(_table(report))
        print()
        print("Criteria: median <= 24 h, P90 <= 48 h, late > 24 h in <= 10 % of forecasts.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
