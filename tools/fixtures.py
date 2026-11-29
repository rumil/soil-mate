"""Build anonymized real-data fixtures from raw Home Assistant dumps.

Workflow (see docs/decisions.md D-010):

1. Raw data is pulled read-only from Home Assistant through the MCP server (``ha_get_history``,
   ``source=statistics, period=hour`` and ``source=history``) and saved unmodified under the
   gitignored ``tests/fixtures/raw/stats/`` and ``tests/fixtures/raw/history/``.
2. ``tests/fixtures/raw/mapping.json`` (gitignored) maps anonymous plant labels to species and the
   real entity ids, holds the time shift in whole days and a list of forbidden terms.
3. ``uv run python -m tools.fixtures build`` writes ``tests/fixtures/real/<label>.json`` and
   ``tests/fixtures/real/air.json``. Output contains no entity ids, names, areas or time zone.
4. ``uv run python -m tools.fixtures check`` (also run by the test suite) scans committed fixtures
   for anything that looks like private data.

Output format (version 1), timestamps are UTC epoch seconds after the shift:

    {"format": 1, "label": "plant_a", "species": "...",
     "hourly": {"moisture": [[start, mean, min, max], ...], "conductivity": [...],
                "soil_temperature": [...]},
     "raw": {"moisture": [[ts, value_or_null], ...]}}

Fixtures are refreshed only when the project owner asks for it.
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from collections.abc import Iterable, Iterator
from datetime import datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "tests" / "fixtures" / "raw"
OUT = ROOT / "tests" / "fixtures" / "real"
FORMAT_VERSION = 1
DAY = 86_400

# Key in mapping "entities" -> key in fixture "hourly".
HOURLY_KEYS = {
    "moisture": "moisture",
    "conductivity": "conductivity",
    "temperature": "soil_temperature",
}
RAW_KEYS = {"moisture": "moisture"}
AIR_KEYS = {"humidity": "humidity", "temperature": "temperature"}

ENTITY_ID_RE = re.compile(r"\b[a-z_]+\.[a-z0-9_]{3,}\b")
MAC_RE = re.compile(r"\b[0-9a-f]{2}(?::[0-9a-f]{2}){5}\b", re.IGNORECASE)
IP_RE = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")


def _load_dumps(folder: Path) -> list[dict[str, Any]]:
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted(folder.glob("*.json"))]


def _entities(dumps: Iterable[dict[str, Any]]) -> Iterator[dict[str, Any]]:
    for dump in dumps:
        yield from dump.get("data", {}).get("entities", [])


def _to_float(value: Any) -> float | None:
    try:
        number = float(value)
    except TypeError, ValueError:
        return None
    return None if math.isnan(number) else number


def collect_hourly(dumps: list[dict[str, Any]], entity_id: str, shift_s: int) -> list[list[float]]:
    """Merge hourly statistics rows for one entity across dumps; dedupe on start time."""
    rows: dict[int, list[float]] = {}
    for entity in _entities(dumps):
        if entity.get("entity_id") != entity_id:
            continue
        for row in entity.get("statistics") or []:
            start = int(row["start"]) // 1000 + shift_s
            values = [_to_float(row.get(k)) for k in ("mean", "min", "max")]
            if any(v is None for v in values):
                continue
            rows[start] = [start, *(round(v, 2) for v in values if v is not None)]
    return [rows[k] for k in sorted(rows)]


def collect_raw(dumps: list[dict[str, Any]], entity_id: str, shift_s: int) -> list[list[Any]]:
    """Merge raw state rows for one entity; non-numeric states become null (data gaps)."""
    rows: dict[int, list[Any]] = {}
    for entity in _entities(dumps):
        if entity.get("entity_id") != entity_id:
            continue
        for row in entity.get("states") or []:
            stamp = row.get("last_updated") or row.get("last_changed")
            if stamp is None:
                continue
            if isinstance(stamp, (int, float)):
                ts = int(stamp)
            else:
                # Each query window starts with a synthetic snapshot of the state at start_time
                # (whole seconds, no microseconds). Real updates always carry microseconds.
                if "." not in str(stamp):
                    continue
                ts = int(datetime.fromisoformat(str(stamp)).timestamp())
            ts += shift_s
            value = _to_float(row.get("state"))
            rows[ts] = [ts, None if value is None else round(value, 2)]
    return [rows[k] for k in sorted(rows)]


def build(raw: Path = RAW, out: Path = OUT) -> list[Path]:
    """Write anonymized fixtures and return their paths."""
    mapping = json.loads((raw / "mapping.json").read_text(encoding="utf-8"))
    shift_s = int(mapping["shift_days"]) * DAY
    stats = _load_dumps(raw / "stats")
    history = _load_dumps(raw / "history")
    out.mkdir(parents=True, exist_ok=True)
    written: list[Path] = []

    for label, plant in sorted(mapping["plants"].items()):
        entities = plant["entities"]
        fixture = {
            "format": FORMAT_VERSION,
            "label": label,
            "species": plant["species"],
            "hourly": {
                name: collect_hourly(stats, entities[key], shift_s)
                for key, name in HOURLY_KEYS.items()
                if key in entities
            },
            "raw": {
                name: collect_raw(history, entities[key], shift_s)
                for key, name in RAW_KEYS.items()
                if key in entities
            },
        }
        written.append(_write(out / f"{label}.json", fixture))

    air = mapping.get("air", {})
    air_fixture = {
        "format": FORMAT_VERSION,
        "label": "air",
        "hourly": {
            name: collect_hourly(stats, air[key], shift_s) for key, name in AIR_KEYS.items()
        },
        "raw": {name: collect_raw(history, air[key], shift_s) for key, name in AIR_KEYS.items()},
    }
    written.append(_write(out / "air.json", air_fixture))
    return written


def _write(path: Path, fixture: dict[str, Any]) -> Path:
    """Write JSON with one data row per line so diffs stay readable."""
    lines = ["{"]
    items = list(fixture.items())
    for i, (key, value) in enumerate(items):
        comma = "," if i < len(items) - 1 else ""
        if isinstance(value, dict) and value and all(isinstance(v, list) for v in value.values()):
            lines.append(f"  {json.dumps(key)}: {{")
            series = list(value.items())
            for j, (name, rows) in enumerate(series):
                inner = ",\n".join(f"      {json.dumps(r, separators=(',', ':'))}" for r in rows)
                tail = "," if j < len(series) - 1 else ""
                lines.append(
                    f"    {json.dumps(name)}: [\n{inner}\n    ]{tail}"
                    if rows
                    else f"    {json.dumps(name)}: []{tail}"
                )
            lines.append(f"  }}{comma}")
        else:
            lines.append(f"  {json.dumps(key)}: {json.dumps(value)}{comma}")
    lines.append("}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def _strings(node: Any) -> Iterator[str]:
    if isinstance(node, str):
        yield node
    elif isinstance(node, dict):
        for key, value in node.items():
            yield str(key)
            yield from _strings(value)
    elif isinstance(node, list):
        for item in node:
            yield from _strings(item)


def find_private_data(folder: Path = OUT, extra_terms: Iterable[str] = ()) -> list[str]:
    """Return problems found in committed fixtures. Only string values and keys are scanned."""
    terms = [t.lower() for t in extra_terms]
    problems: list[str] = []
    for path in sorted(folder.rglob("*.json")):
        for text in _strings(json.loads(path.read_text(encoding="utf-8"))):
            low = text.lower()
            for regex, what in ((ENTITY_ID_RE, "entity id"), (MAC_RE, "MAC"), (IP_RE, "IP")):
                if regex.search(text) and not _is_species(text):
                    problems.append(f"{path.name}: looks like {what}: {text!r}")
            problems.extend(f"{path.name}: forbidden term in {text!r}" for t in terms if t in low)
    return problems


def _is_species(text: str) -> bool:
    # Binomial names like "Spathiphyllum" or "Ficus lyrata" never contain dots; abbreviations such
    # as "var." would, so allow a capitalised first word.
    return text[:1].isupper()


def private_terms(raw: Path = RAW) -> list[str]:
    mapping_path = raw / "mapping.json"
    if not mapping_path.exists():
        return []
    mapping = json.loads(mapping_path.read_text(encoding="utf-8"))
    terms = list(mapping.get("forbidden_terms", []))
    for plant in mapping.get("plants", {}).values():
        terms.extend(plant.get("entities", {}).values())
    terms.extend(mapping.get("air", {}).values())
    return terms


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m tools.fixtures", description=__doc__.split("\n")[0]
    )
    parser.add_argument("command", choices=["build", "check"])
    args = parser.parse_args(argv)
    if args.command == "build":
        for path in build():
            print(f"wrote {path.relative_to(ROOT)} ({path.stat().st_size // 1024} KiB)")
    problems = find_private_data(extra_terms=private_terms())
    for problem in problems:
        print(f"PRIVATE DATA? {problem}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
