"""Tests for the fixture anonymizer and the committed-fixture privacy guard."""

import json
from pathlib import Path

from tools import fixtures

REAL = Path(__file__).parents[1] / "fixtures" / "real"


def test_committed_fixtures_contain_no_private_data() -> None:
    # In CI there is no mapping.json, so only the generic checks run; locally the private
    # forbidden terms from the gitignored mapping are checked too.
    assert fixtures.find_private_data(REAL, fixtures.private_terms()) == []


def test_committed_fixtures_have_expected_shape() -> None:
    plants = sorted(REAL.glob("plant_*.json"))
    assert len(plants) >= 6
    for path in plants:
        data = json.loads(path.read_text(encoding="utf-8"))
        assert data["format"] == fixtures.FORMAT_VERSION
        assert set(data) == {"format", "label", "species", "hourly", "raw"}
        moisture = data["hourly"]["moisture"]
        assert len(moisture) > 1000
        starts = [row[0] for row in moisture]
        assert starts == sorted(set(starts))
        assert all(row[2] <= row[1] <= row[3] for row in moisture)


def _write_dumps(tmp_path: Path) -> Path:
    raw = tmp_path / "raw"
    (raw / "stats").mkdir(parents=True)
    (raw / "history").mkdir()
    (raw / "mapping.json").write_text(
        json.dumps(
            {
                "shift_days": -3,
                "plants": {
                    "plant_a": {"species": "Ficus lyrata", "entities": {"moisture": "sensor.x_m"}}
                },
                "air": {"humidity": "sensor.air_h", "temperature": "sensor.air_t"},
                "forbidden_terms": ["kitchen"],
            }
        )
    )
    stats = {
        "data": {
            "entities": [
                {
                    "entity_id": "sensor.x_m",
                    "statistics": [
                        {"start": 86_400_000 * 10, "mean": 40.123, "min": 39, "max": 41},
                        {"start": 86_400_000 * 10, "mean": 40.123, "min": 39, "max": 41},
                        {"start": 86_400_000 * 10 + 3_600_000, "mean": None, "min": 1, "max": 2},
                    ],
                }
            ]
        }
    }
    history = {
        "data": {
            "entities": [
                {
                    "entity_id": "sensor.x_m",
                    "states": [
                        {"state": "40", "last_updated": "1970-01-11T00:00:00+00:00"},
                        {"state": "41", "last_updated": "1970-01-11T00:05:00.123+00:00"},
                        {"state": "unavailable", "last_updated": "1970-01-11T00:10:00.456+00:00"},
                    ],
                }
            ]
        }
    }
    (raw / "stats" / "a.json").write_text(json.dumps(stats))
    (raw / "history" / "a.json").write_text(json.dumps(history))
    return raw


def test_build_shifts_dedupes_and_keeps_gaps(tmp_path: Path) -> None:
    raw = _write_dumps(tmp_path)
    out = tmp_path / "out"
    fixtures.build(raw, out)
    data = json.loads((out / "plant_a.json").read_text())
    shift = -3 * fixtures.DAY
    assert data["hourly"]["moisture"] == [[86_400 * 10 + shift, 40.12, 39.0, 41.0]]
    # The whole-second window snapshot is dropped; "unavailable" becomes a null gap.
    assert data["raw"]["moisture"] == [
        [86_400 * 10 + 300 + shift, 41.0],
        [86_400 * 10 + 600 + shift, None],
    ]
    assert "sensor.x_m" not in (out / "plant_a.json").read_text()
    assert fixtures.find_private_data(out, fixtures.private_terms(raw)) == []


def test_privacy_guard_flags_entity_ids_and_terms(tmp_path: Path) -> None:
    (tmp_path / "bad.json").write_text(
        json.dumps({"note": "from sensor.kitchen_soil", "x": "Kitchen"})
    )
    problems = fixtures.find_private_data(tmp_path, ["kitchen"])
    assert any("entity id" in p for p in problems)
    assert sum("forbidden term" in p for p in problems) == 2
