"""Reference set of waterings for detection and forecast tests (brief section 13).

The owner confirms waterings semi-automatically: this tool proposes candidates from the committed
fixtures, the owner accepts, rejects or adds events, and the result is committed as
``tests/fixtures/reference/waterings.json`` (anonymized times, same shift as the fixtures).

    uv run python -m tools.reference propose   # candidates.json + private report with real dates

``waterings.json`` (format 2) holds, per plant, the confirmed waterings inside the review window
(``window_start`` onwards) with their source: ``owner_log`` (the owner's care log; waterings and
liquid fertilizing, which is given with water) or ``sensor_review`` (not logged, but a sustained rise
of at least 10 pp held for 12 h, reviewed by hand). It also lists detections judged false, unclear
ones (``unknown``, scored neither way) and logged waterings with no sensor response at all.

The private report (``.private/reports/``) shows real local dates so the owner can compare with
their own notes; it is never committed.
"""

from __future__ import annotations

import json
import sys
from collections import Counter
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from custom_components.soil_mate.core.detection import HourStat, detect

ROOT = Path(__file__).resolve().parents[1]
REAL = ROOT / "tests" / "fixtures" / "real"
REFERENCE = ROOT / "tests" / "fixtures" / "reference"
MAPPING = ROOT / "tests" / "fixtures" / "raw" / "mapping.json"
PRIVATE = ROOT / ".private" / "reports"
GROUP_DAY_MIN = 3  # plants watered on the same day: a household "watering day"
MISSED_MIN_RISE = 4.0  # pp; smaller movements on a watering day are sensor noise


def load_hours(path: Path) -> tuple[dict[str, Any], list[HourStat]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    hours = [
        HourStat(
            datetime.fromtimestamp(start, UTC),
            mean,
            low if low is not None else mean,
            high if high is not None else mean,
        )
        for start, mean, low, high in data["hourly"]["moisture"]
        if mean is not None
    ]
    return data, hours


def propose() -> dict[str, list[dict[str, Any]]]:
    """Detected waterings per fixture, with hints for the owner's review."""
    detected: dict[str, list[dict[str, Any]]] = {}
    for path in sorted(REAL.glob("plant_*.json")):
        data, hours = load_hours(path)
        result = detect(hours)
        detected[data["label"]] = [
            {
                "at": int(w.at.timestamp()),
                "before": round(w.before, 1),
                "after": round(w.after, 1),
                "peak": round(w.peak, 1),
                "slow": w.slow,
            }
            for w in result.waterings
        ]
    days = Counter(
        datetime.fromtimestamp(item["at"], UTC).date()
        for items in detected.values()
        for item in items
    )
    for items in detected.values():
        previous: int | None = None
        for item in items:
            day = datetime.fromtimestamp(item["at"], UTC).date()
            hints = []
            if days[day] >= GROUP_DAY_MIN:
                hints.append(f"same day as {days[day] - 1} other plants")
            if item["after"] - item["before"] < 10:
                hints.append("small rise")
            if previous is not None and item["at"] - previous < 2 * 86400:
                hints.append("under 2 days after the previous one")
            item["hints"] = hints
            previous = item["at"]
    return detected


PL_DAYS = ("pon", "wt", "śr", "czw", "pt", "sob", "nd")
PL_HINTS = {
    "same day": "tego dnia też {n} inne rośliny",
    "small rise": "mały wzrost",
    "under 2 days": "mniej niż 2 dni po poprzednim",
}


def _pl_hint(hint: str) -> str:
    if hint.startswith("same day as "):
        return PL_HINTS["same day"].format(n=hint.split()[3])
    return PL_HINTS["small rise"] if hint == "small rise" else PL_HINTS["under 2 days"]


def _missing_on_group_days(
    detected: dict[str, list[dict[str, Any]]],
) -> dict[str, list[tuple[datetime, float]]]:
    """Household watering days on which a plant has no detection, with its largest level rise."""
    days = Counter(
        datetime.fromtimestamp(item["at"], UTC).date()
        for items in detected.values()
        for item in items
    )
    group_days = sorted(day for day, count in days.items() if count >= GROUP_DAY_MIN)
    missing: dict[str, list[tuple[datetime, float]]] = {}
    for path in sorted(REAL.glob("plant_*.json")):
        data, hours = load_hours(path)
        label = data["label"]
        have = {datetime.fromtimestamp(i["at"], UTC).date() for i in detected[label]}
        levels = detect(hours).levels
        for day in group_days:
            if day in have:
                continue
            idx = [k for k, h in enumerate(hours) if h.start.date() == day]
            if not idx:
                continue
            rise = max(
                (hours[k].max - min(levels[max(0, k - 3) : k] or [levels[k]]) for k in idx),
                default=0.0,
            )
            if rise < MISSED_MIN_RISE:
                continue  # the reading did not move: not watered that day
            start = datetime(day.year, day.month, day.day, 12, tzinfo=UTC)
            missing.setdefault(label, []).append((start, rise))
    return missing


def _private_report(detected: dict[str, list[dict[str, Any]]]) -> str:
    mapping = json.loads(MAPPING.read_text(encoding="utf-8"))
    shift = timedelta(days=int(mapping["shift_days"]))
    zone = ZoneInfo("Europe/Warsaw")
    lines = [
        "# Zbiór wzorcowy podlań: kandydaci do zatwierdzenia",
        "",
        "Daty są prawdziwe (czas lokalny). Godzina = początek godziny, w której wilgotność skoczyła.",
        "Dla każdej pozycji: OK / nie / inna data. Dopisz podlania, których brakuje.",
        "",
    ]
    for label, items in detected.items():
        species = mapping["plants"][label]["species"]
        lines += [f"## {label}: {species} ({len(items)})", ""]
        lines += ["| # | Data | Przed → po | Uwagi |", "|---|---|---|---|"]
        for n, item in enumerate(items, 1):
            real = (datetime.fromtimestamp(item["at"], UTC) - shift).astimezone(zone)
            hints = ", ".join(_pl_hint(h) for h in item["hints"])
            lines.append(
                f"| {n} | {PL_DAYS[real.weekday()]} {real:%d.%m %H:00} "
                f"| {item['before']:.0f} → {item['after']:.0f} % | {hints} |"
            )
        lines.append("")
    lines += [
        "## Możliwe pominięte",
        "",
        "Dni, w których podlano co najmniej 3 rośliny, a ta roślina nie ma wykrycia. Podano",
        "największy chwilowy skok odczytu tego dnia (pominięte, gdy poniżej 4 pp). Jeśli była podlana, dopisz.",
        "",
        "| Roślina | Dzień | Największy skok |",
        "|---|---|---|",
    ]
    for label, missed in _missing_on_group_days(detected).items():
        for start, rise in missed:
            real = (start - shift).astimezone(zone)
            lines.append(f"| {label} | {PL_DAYS[real.weekday()]} {real:%d.%m} | {rise:.0f} pp |")
    return "\n".join(lines) + "\n"


def main(argv: list[str]) -> int:
    if argv[:1] != ["propose"]:
        print(__doc__)
        return 2
    detected = propose()
    REFERENCE.mkdir(parents=True, exist_ok=True)
    out = REFERENCE / "candidates.json"
    out.write_text(json.dumps({"format": 1, "candidates": detected}, indent=1) + "\n")
    print(f"wrote {out.relative_to(ROOT)}")
    if MAPPING.exists():
        PRIVATE.mkdir(parents=True, exist_ok=True)
        report = PRIVATE / "m2-reference-candidates.pl.md"
        report.write_text(_private_report(detected), encoding="utf-8")
        print(f"wrote {report.relative_to(ROOT)} (private)")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
