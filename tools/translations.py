"""Check that every translation has the same keys and placeholders as strings.json.

    uv run python -m tools.translations

Exits with 1 and lists missing or extra keys and placeholder mismatches per language.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

BASE = Path(__file__).resolve().parents[1] / "custom_components" / "soil_mate"
PLACEHOLDER = re.compile(r"\{(\w+)\}")


def flatten(data: Any, prefix: str = "") -> dict[str, str]:
    if isinstance(data, dict):
        out: dict[str, str] = {}
        for key, value in data.items():
            out |= flatten(value, f"{prefix}.{key}" if prefix else key)
        return out
    return {prefix: str(data)}


def problems() -> dict[str, list[str]]:
    source = flatten(json.loads((BASE / "strings.json").read_text(encoding="utf-8")))
    report: dict[str, list[str]] = {}
    for path in sorted((BASE / "translations").glob("*.json")):
        found = flatten(json.loads(path.read_text(encoding="utf-8")))
        issues = [f"missing: {k}" for k in sorted(set(source) - set(found))]
        issues += [f"extra: {k}" for k in sorted(set(found) - set(source))]
        for key in sorted(set(source) & set(found)):
            want = set(PLACEHOLDER.findall(source[key]))
            have = set(PLACEHOLDER.findall(found[key]))
            if want != have:
                issues.append(f"placeholders differ: {key} {sorted(want)} != {sorted(have)}")
        if issues:
            report[path.stem] = issues
    return report


def main() -> int:
    report = problems()
    for language, issues in report.items():
        print(f"{language}:")
        print("\n".join(f"  {i}" for i in issues))
    if not report:
        print("All translations complete.")
    return 1 if report else 0


if __name__ == "__main__":
    sys.exit(main())
