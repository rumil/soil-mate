"""Built-in species library (JSON data in ``library/``)."""

from __future__ import annotations

import json
import unicodedata
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final

from ..core.profile import FIELDS, Layer, Origin, normalize

LIBRARY_DIR: Final = Path(__file__).resolve().parent.parent / "library"
FORMAT_VERSION: Final = 1


@dataclass(frozen=True, slots=True)
class SpeciesEntry:
    """One library profile."""

    species_id: str
    scientific_name: str
    rank: str
    synonyms: tuple[str, ...]  # earlier or alternative scientific names of the same plant
    gbif_key: int | None
    names: Mapping[str, tuple[str, ...]]
    values: Mapping[str, Any]
    refs: Mapping[str, tuple[str, ...]]
    notes: Mapping[str, str]
    sources: Mapping[str, Mapping[str, str]]
    rationale: str

    def layer(self) -> Layer:
        return Layer(Origin.LIBRARY, self.values, self.refs, self.notes)

    def label(self, language: str) -> str:
        """``"Peace lily (Spathiphyllum)"`` in the given language, falling back to English."""
        names = self.names.get(language) or self.names.get("en") or ()
        return (
            f"{names[0][:1].upper()}{names[0][1:]} ({self.scientific_name})"
            if names
            else self.scientific_name
        )


def fold(text: str) -> str:
    """Case- and accent-insensitive search key (``Skrzydłokwiat`` → ``skrzydlokwiat``)."""
    text = text.replace("ł", "l").replace("Ł", "L")
    decomposed = unicodedata.normalize("NFKD", text)
    return " ".join(
        "".join(c for c in decomposed if not unicodedata.combining(c)).casefold().split()
    )


class LibraryError(ValueError):
    """A library file is invalid."""


def parse_entry(data: Mapping[str, Any]) -> SpeciesEntry:
    """Validate one library file against the profile rules."""
    if data.get("format") != FORMAT_VERSION:
        raise LibraryError(f"{data.get('id')}: unsupported format {data.get('format')}")
    fields = data["fields"]
    missing = set(FIELDS) - set(fields)
    if missing:
        raise LibraryError(f"{data['id']}: missing fields {sorted(missing)}")
    sources = data.get("sources", {})
    synonyms = data.get("synonyms", [])
    if not isinstance(synonyms, list) or not all(isinstance(s, str) and s for s in synonyms):
        raise LibraryError(f"{data['id']}: synonyms must be a list of names")
    if fold(data["scientific_name"]) in {fold(s) for s in synonyms}:
        raise LibraryError(f"{data['id']}: the scientific name is not its own synonym")
    values: dict[str, Any] = {}
    refs: dict[str, tuple[str, ...]] = {}
    notes: dict[str, str] = {}
    for name in FIELDS:
        item = fields[name]
        values[name] = normalize(name, item["value"])
        refs[name] = tuple(item.get("refs", ()))
        unknown = set(refs[name]) - set(sources)
        if unknown:
            raise LibraryError(f"{data['id']}.{name}: unknown source {sorted(unknown)}")
        if not refs[name] and not item.get("note"):
            raise LibraryError(f"{data['id']}.{name}: no source and no note")
        if item.get("note"):
            notes[name] = str(item["note"])
    return SpeciesEntry(
        species_id=str(data["id"]),
        scientific_name=str(data["scientific_name"]),
        rank=str(data.get("rank", "species")),
        synonyms=tuple(synonyms),
        gbif_key=data.get("gbif_key"),
        names={lang: tuple(n) for lang, n in data.get("names", {}).items()},
        values=values,
        refs=refs,
        notes=notes,
        sources=sources,
        rationale=str(data.get("rationale", "")),
    )


class Library:
    """All library entries, searchable by scientific, common and alias names."""

    def __init__(self, entries: Iterable[SpeciesEntry]) -> None:
        self._entries = {e.species_id: e for e in entries}
        self._index: list[tuple[str, str]] = []
        for entry in self._entries.values():
            for name in (
                entry.scientific_name,
                *entry.synonyms,
                *(n for names in entry.names.values() for n in names),
            ):
                self._index.append((fold(name), entry.species_id))

    @classmethod
    def load(cls, folder: Path = LIBRARY_DIR) -> Library:
        """Blocking file I/O: call from an executor."""
        return cls(
            parse_entry(json.loads(p.read_text(encoding="utf-8")))
            for p in sorted(folder.glob("*.json"))
        )

    def __len__(self) -> int:
        return len(self._entries)

    def entries(self) -> list[SpeciesEntry]:
        return list(self._entries.values())

    def get(self, species_id: str) -> SpeciesEntry | None:
        return self._entries.get(species_id)

    def by_scientific_name(self, name: str) -> SpeciesEntry | None:
        key = fold(name)
        return next((e for e in self._entries.values() if fold(e.scientific_name) == key), None)

    def search(self, query: str, limit: int = 10) -> list[SpeciesEntry]:
        """Exact name matches first, then prefix, then substring."""
        key = fold(query)
        if not key:
            return []
        ranked: dict[str, int] = {}
        for name, species_id in self._index:
            rank = 0 if name == key else 1 if name.startswith(key) else 2 if key in name else None
            if rank is not None:
                ranked[species_id] = min(rank, ranked.get(species_id, rank))
        ordered = sorted(ranked, key=lambda s: (ranked[s], self._entries[s].scientific_name))
        return [self._entries[s] for s in ordered[:limit]]
