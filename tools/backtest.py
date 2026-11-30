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


def load_reference() -> dict[str, Any] | None:
    path = REFERENCE / "waterings.json"
    if not path.exists():
        return None
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def confirmed_waterings(label: str) -> list[datetime] | None:
    """Reference waterings inside its window, detected ones before it; None without a reference."""
    reference = load_reference()
    if reference is None or label not in reference["plants"]:
        return None
    start = datetime.fromtimestamp(reference["window_start"], UTC)
    _, hours = load_hours(REAL / f"{label}.json")
    before = [w.at for w in detect(hours).waterings if w.at < start]
    inside = [datetime.fromtimestamp(i["at"], UTC) for i in reference["plants"][label]["waterings"]]
    return sorted([*before, *inside])


MATCH = timedelta(hours=6)


def detection_score() -> dict[str, Any] | None:
    """Detection vs the confirmed reference set (brief §13: >= 95 %, <= 1 false/plant/month)."""
    reference = load_reference()
    if reference is None:
        return None
    start = datetime.fromtimestamp(reference["window_start"], UTC)
    out: dict[str, Any] = {}
    for label, ref in reference["plants"].items():
        _, hours = load_hours(REAL / f"{label}.json")
        found = [w.at for w in detect(hours).waterings if w.at >= start]
        truth = [datetime.fromtimestamp(i["at"], UTC) for i in ref["waterings"]]
        owner = [
            datetime.fromtimestamp(i["at"], UTC)
            for i in ref["waterings"]
            if i["source"] == "owner_log"
        ]
        unknown = [datetime.fromtimestamp(t, UTC) for t in ref["unknown"]]

        def near(at: datetime, items: list[datetime]) -> bool:
            return any(abs(at - x) <= MATCH for x in items)

        months = (hours[-1].start - start).total_seconds() / 86400 / 30
        false = [f for f in found if not near(f, truth) and not near(f, unknown)]
        out[label] = {
            "waterings": len(truth),
            "detected": sum(near(t, found) for t in truth),
            "owner_logged": len(owner),
            "owner_logged_detected": sum(near(t, found) for t in owner),
            "false": len(false),
            "false_per_month": round(len(false) / months, 2),
            "unknown": len(unknown),
            "months": round(months, 2),
        }
    return out


def _detection_table(score: dict[str, Any]) -> str:
    lines = [
        "| Plant | Reference waterings | Detected | Owner-logged detected | False | False / month |",
        "|---|---|---|---|---|---|",
    ]
    for label, s in score.items():
        lines.append(
            f"| {label} | {s['waterings']} | {s['detected']} | "
            f"{s['owner_logged_detected']} / {s['owner_logged']} | {s['false']} "
            f"| {s['false_per_month']} |"
        )
    total = sum(s["waterings"] for s in score.values())
    hit = sum(s["detected"] for s in score.values())
    owner = sum(s["owner_logged"] for s in score.values())
    owner_hit = sum(s["owner_logged_detected"] for s in score.values())
    worst = max(s["false_per_month"] for s in score.values())
    lines.append(
        f"| **all** | {total} | {hit} ({hit / total:.1%}) | {owner_hit} / {owner} "
        f"({owner_hit / owner:.1%}) | {sum(s['false'] for s in score.values())} | max {worst} |"
    )
    return "\n".join(lines)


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


def thresholds() -> dict[str, Any]:
    """Learned (anchor) threshold vs the absolute profile level, per pot (brief 6.2)."""
    from custom_components.soil_mate.core.status import FALLBACK_CHECK_SOIL  # noqa: PLC0415

    library = Library.load()
    out: dict[str, Any] = {}
    for path in sorted(REAL.glob("plant_*.json")):
        data, hours = load_hours(path)
        style = plant_profile(
            library, species_id=SPECIES[data["species"]], scientific_name=None, overrides={}
        ).watering_style
        detection = detect(hours)
        cycles = build_cycles(hours, detection, waterings=confirmed_waterings(data["label"]))
        everything = [c for c in cycles if c.plateau is not None]
        anchor = wet_anchor(everything)
        learned = watering_threshold(anchor, style) if anchor else None
        absolute = FALLBACK_CHECK_SOIL[style]
        befores = sorted(c.before for c in cycles)
        complete = [c for c in cycles if c.complete and c.points]

        def reached(level: float | None, cs: list[Cycle] = complete) -> int:
            if level is None:
                return 0
            return sum(first_below(list(c.points), level) is not None for c in cs)

        out[data["label"]] = {
            "species": data["species"],
            "style": style.value,
            "anchor": round(anchor, 1) if anchor else None,
            "learned": round(learned, 1) if learned else None,
            "learned_share_of_anchor": round(learned / anchor, 2) if anchor and learned else None,
            "absolute": absolute,
            "absolute_share_of_anchor": round(absolute / anchor, 2) if anchor else None,
            "owner_median_level_before_watering": round(median(befores), 1) if befores else None,
            "cycles": len(complete),
            "cycles_reaching_learned": reached(learned),
            "cycles_reaching_absolute": reached(absolute),
        }
    return out


def _threshold_table(report: dict[str, Any]) -> str:
    lines = [
        "| Plant | Style | Wet anchor | Learned threshold | = anchor x | Absolute | = anchor x "
        "| Owner waters at (median) | Cycles reaching learned / absolute |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for label, r in report.items():
        lines.append(
            f"| {label} ({r['species']}) | {r['style']} | {r['anchor']} | {r['learned']} "
            f"| {r['learned_share_of_anchor']} | {r['absolute']} | {r['absolute_share_of_anchor']} "
            f"| {r['owner_median_level_before_watering']} "
            f"| {r['cycles_reaching_learned']} / {r['cycles_reaching_absolute']} of {r['cycles']} |"
        )
    return "\n".join(lines)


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
    levels = thresholds()
    detection = detection_score()
    if "--json" in argv:
        print(
            json.dumps({"forecast": report, "thresholds": levels, "detection": detection}, indent=1)
        )
    else:
        if detection:
            print("## Detection (reference set)\n")
            print(_detection_table(detection))
            print("\nCriteria: >= 95 % detected, <= 1 false detection per plant per month.\n")
        print("## Forecast\n")
        print(_table(report))
        print()
        print("Criteria: median <= 24 h, P90 <= 48 h, late > 24 h in <= 10 % of forecasts.")
        print("\n## Thresholds\n")
        print(_threshold_table(levels))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
