"""Replay the M1 fallback status over the committed real-data fixtures.

Safety: never a "water" task. Load: one check-soil occurrence per dry spell, not per reading.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest

from custom_components.soil_mate.core.status import PlantInputs, PlantStatus, evaluate
from custom_components.soil_mate.core.tasks import TaskType
from custom_components.soil_mate.knowledge.library import Library
from custom_components.soil_mate.knowledge.resolver import plant_profile

REAL = Path(__file__).parents[1] / "fixtures" / "real"
SPECIES = {
    "Pilea peperomioides": "pilea_peperomioides",
    "Dracaena fragrans": "dracaena_fragrans",
    "Ficus lyrata": "ficus_lyrata",
    "Anthurium andraeanum": "anthurium_andraeanum",
    "Philodendron hederaceum": "philodendron_hederaceum",
    "Spathiphyllum": "spathiphyllum",
}


@pytest.mark.parametrize("path", sorted(REAL.glob("plant_*.json")), ids=lambda p: p.stem)
def test_fallback_replay(path: Path) -> None:
    data = json.loads(path.read_text(encoding="utf-8"))
    profile = plant_profile(
        Library.load(), species_id=SPECIES[data["species"]], scientific_name=None, overrides={}
    )
    dry_since = None
    keys: set[str] = set()
    rows = data["hourly"]["moisture"]
    for start, mean, _low, _high in rows:
        now = datetime.fromtimestamp(start, UTC)
        result = evaluate(PlantInputs("p", now, profile, True, mean, now, dry_since=dry_since))
        dry_since = result.dry_since
        assert result.status in (PlantStatus.OK, PlantStatus.CHECK_SOIL)
        assert all(t.task_type is TaskType.CHECK_SOIL for t in result.tasks)
        keys.update(t.key for t in result.tasks)
    months = len(rows) / 24 / 30
    assert len(keys) / months <= 6
