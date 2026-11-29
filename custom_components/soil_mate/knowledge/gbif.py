"""GBIF name normalization (https://api.gbif.org, no key, CC BY 4.0 backbone)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Final

import aiohttp

API: Final = "https://api.gbif.org"
TIMEOUT: Final = aiohttp.ClientTimeout(total=15)


class GbifError(Exception):
    """GBIF could not be reached or answered unexpectedly."""


@dataclass(frozen=True, slots=True)
class NameMatch:
    """Accepted name for a query."""

    key: int
    scientific_name: str
    canonical_name: str
    rank: str
    match_type: str


async def _get(session: aiohttp.ClientSession, path: str, params: dict[str, Any]) -> Any:
    try:
        async with session.get(f"{API}{path}", params=params, timeout=TIMEOUT) as resp:
            resp.raise_for_status()
            return await resp.json()
    except (aiohttp.ClientError, TimeoutError) as err:
        raise GbifError(str(err)) from err


def _accepted(data: dict[str, Any]) -> NameMatch | None:
    usage = data.get("acceptedUsage") or data.get("usage")
    if not usage or not usage.get("key"):
        return None
    return NameMatch(
        key=int(usage["key"]),
        scientific_name=str(usage.get("name", "")),
        canonical_name=str(usage.get("canonicalName") or usage.get("name", "")),
        rank=str(usage.get("rank", "")).lower(),
        match_type=str(data.get("diagnostics", {}).get("matchType", "")),
    )


async def match_name(session: aiohttp.ClientSession, name: str) -> NameMatch | None:
    """Scientific name or synonym → accepted name; falls back to a vernacular search."""
    data = await _get(session, "/v2/species/match", {"scientificName": name, "kingdom": "Plantae"})
    found = _accepted(data)
    if found and found.match_type in ("EXACT", "FUZZY"):
        return found
    hits = await _get(
        session,
        "/v1/species/search",
        {"q": name, "qField": "VERNACULAR", "limit": 5, "status": "ACCEPTED"},
    )
    for hit in hits.get("results", []):
        if hit.get("kingdom") == "Plantae" and hit.get("canonicalName"):
            return await match_name_exact(session, str(hit["canonicalName"]))
    return None


async def match_name_exact(session: aiohttp.ClientSession, name: str) -> NameMatch | None:
    data = await _get(session, "/v2/species/match", {"scientificName": name, "kingdom": "Plantae"})
    return _accepted(data)
