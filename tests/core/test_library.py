"""Built-in library: every profile valid, sourced, searchable; resolver behaviour."""

from __future__ import annotations

import json

import pytest

from custom_components.soil_mate.core.profile import FIELDS, Origin
from custom_components.soil_mate.knowledge.library import (
    LIBRARY_DIR,
    Library,
    LibraryError,
    fold,
    parse_entry,
)
from custom_components.soil_mate.knowledge.resolver import plant_profile

OWNER_SPECIES = {
    "pilea_peperomioides",
    "dracaena_fragrans",
    "ficus_lyrata",
    "anthurium_andraeanum",
    "philodendron_hederaceum",
    "spathiphyllum",
}


@pytest.fixture(scope="module")
def library() -> Library:
    return Library.load()


def test_library_contains_required_species_with_sources(library: Library) -> None:
    assert {e.species_id for e in (library.get(s) for s in OWNER_SPECIES) if e} >= OWNER_SPECIES
    for path in LIBRARY_DIR.glob("*.json"):
        data = json.loads(path.read_text(encoding="utf-8"))
        assert path.stem == data["id"]
        assert data["sources"], data["id"]
        assert all(s["url"].startswith("https://") for s in data["sources"].values())
        assert set(data["names"]) >= {"en", "pl"}
        assert set(data["fields"]) == set(FIELDS)


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("Skrzydłokwiat", "spathiphyllum"),
        ("peace lily", "spathiphyllum"),
        ("fikus lirolistny", "ficus_lyrata"),
        ("Sansevieria trifasciata", "dracaena_trifasciata"),
        ("Calathea makoyana", "goeppertia_makoyana"),
        ("Saintpaulia", "streptocarpus_ionanthus"),
        ("lobiwia", "lobivia_ancistrophora"),
        ("Echinopsis ancistrophora", "lobivia_ancistrophora"),
        ("snake plant", "dracaena_trifasciata"),
        ("Chinese money", "pilea_peperomioides"),
        ("dracena", "dracaena_fragrans"),
        ("flamingo", "anthurium_andraeanum"),
        ("filodendron pnący", "philodendron_hederaceum"),
    ],
)
def test_search(library: Library, query: str, expected: str) -> None:
    assert library.search(query)[0].species_id == expected


def test_search_edge_cases(library: Library) -> None:
    assert library.search("   ") == []
    assert library.search("zzzz") == []
    assert library.by_scientific_name("ficus LYRATA").species_id == "ficus_lyrata"  # type: ignore[union-attr]
    assert library.by_scientific_name("Alocasia") is None
    assert fold("Łódź  Ficus") == "lodz ficus"
    assert library.get("spathiphyllum").label("pl") == "Skrzydłokwiat (Spathiphyllum)"  # type: ignore[union-attr]
    assert library.get("spathiphyllum").label("de") == "Peace lily (Spathiphyllum)"  # type: ignore[union-attr]


def test_parse_entry_rejects_bad_files(library: Library) -> None:
    good = json.loads((LIBRARY_DIR / "ficus_lyrata.json").read_text(encoding="utf-8"))
    for broken in (
        {**good, "format": 2},
        {**good, "fields": {k: v for k, v in good["fields"].items() if k != "watering_style"}},
        {
            **good,
            "fields": {
                **good["fields"],
                "watering_style": {"value": "top_dry", "refs": ["nowhere"]},
            },
        },
        {**good, "fields": {**good["fields"], "watering_style": {"value": "top_dry", "refs": []}}},
        {**good, "synonyms": "Ficus pandurata"},
        {**good, "synonyms": [""]},
        {**good, "synonyms": ["ficus LYRATA"]},
    ):
        with pytest.raises(LibraryError):
            parse_entry(broken)


def test_synonyms_name_one_species_only(library: Library) -> None:
    """A synonym is searched for the species' photo, so it must not be another entry's name."""
    owners: dict[str, str] = {}
    for entry in library.entries():
        for name in (entry.scientific_name, *entry.synonyms):
            assert owners.setdefault(fold(name), entry.species_id) == entry.species_id, name
    assert library.get("dracaena_trifasciata").synonyms == ("Sansevieria trifasciata",)  # type: ignore[union-attr]
    assert library.get("ficus_lyrata").synonyms == ()  # type: ignore[union-attr]


def test_resolver_library_overrides_and_unknown(library: Library) -> None:
    lily = plant_profile(
        library,
        species_id="spathiphyllum",
        scientific_name=None,
        overrides={"air_humidity_min": 55},
    )
    assert lily.origin("watering_style") is Origin.LIBRARY and lily["air_humidity_min"] == 55
    assert lily.origin("air_humidity_min") is Origin.USER and lily.verified and lily.sources

    external = {"pid": "alocasia amazonica", "min_temp": 12, "max_temp": 30}
    pending = plant_profile(
        library,
        species_id=None,
        scientific_name="Alocasia amazonica",
        overrides={},
        external=external,
    )
    assert not pending.verified and pending.origin("temperature_min") is Origin.DEFAULT
    accepted = plant_profile(
        library,
        species_id=None,
        scientific_name="Alocasia amazonica",
        overrides={},
        external=external,
        external_accepted=True,
    )
    assert accepted.verified and accepted.origin("temperature_min") is Origin.OPENPLANTBOOK
    bare = plant_profile(library, species_id="gone", scientific_name="X", overrides={})
    assert bare.verified and bare.origin("watering_style") is Origin.DEFAULT


def test_library_covers_popular_houseplants_in_both_languages(library: Library) -> None:
    """Brief section 5: the owner's 6 species plus 30-50 popular houseplants."""
    assert 36 <= len(library) <= 56
    for entry in library.entries():
        assert entry.names.get("en") and entry.names.get("pl"), entry.species_id
        assert entry.gbif_key, entry.species_id
        assert entry.sources, entry.species_id
        assert 2 <= entry.values["base_drying_days"] <= 60
