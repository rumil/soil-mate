"""Build a plant's effective profile from the library, external data and user overrides."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from ..core.profile import CareProfile, Layer, Origin, resolve
from .library import Library
from .openplantbook import to_layer


def plant_profile(
    library: Library,
    *,
    species_id: str | None,
    scientific_name: str | None,
    overrides: Mapping[str, Any],
    external: Mapping[str, Any] | None = None,
    external_accepted: bool = False,
    generated: Mapping[str, Any] | None = None,
) -> CareProfile:
    """Library species: library + overrides. Other species: external data only after acceptance.

    Until a generated profile is accepted the plant uses the cautious default profile (plus the
    user's own overrides), and ``verified`` is False.
    """
    user = Layer(Origin.USER, overrides)
    entry = library.get(species_id) if species_id else None
    if entry is not None:
        return resolve(
            [entry.layer(), user],
            species_id=entry.species_id,
            scientific_name=entry.scientific_name,
            sources=entry.sources,
            rationale=entry.rationale,
        )
    # Later layers win: the AI only fills what the database lacks (brief 5), the user wins all.
    layers = [user]
    if external and external_accepted:
        layers.insert(0, to_layer(external))
    if generated and external_accepted:
        layers.insert(0, Layer(Origin.AI, generated))
    return resolve(
        layers,
        species_id=None,
        scientific_name=scientific_name,
        verified=external_accepted or not (external or generated),
    )
