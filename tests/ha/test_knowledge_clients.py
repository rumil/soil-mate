"""GBIF and OpenPlantbook clients against mocked HTTP."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker

from custom_components.soil_mate.knowledge.gbif import GbifError, match_name
from custom_components.soil_mate.knowledge.openplantbook import (
    OpenPlantbookAuthError,
    OpenPlantbookClient,
    OpenPlantbookError,
    SearchHit,
    best_pid,
    to_layer,
)

NOW = datetime(2026, 11, 30, tzinfo=UTC)
OPB = "https://open.plantbook.io/api/v1"


async def test_gbif_scientific_and_vernacular(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    session = async_get_clientsession(hass)
    aioclient_mock.get(
        "https://api.gbif.org/v2/species/match",
        params={"scientificName": "Ficus lyrata", "kingdom": "Plantae"},
        json={
            "usage": {
                "key": 5361899,
                "name": "Ficus lyrata Warb.",
                "canonicalName": "Ficus lyrata",
                "rank": "SPECIES",
            },
            "diagnostics": {"matchType": "EXACT"},
        },
    )
    found = await match_name(session, "Ficus lyrata")
    assert found and found.key == 5361899 and found.rank == "species"

    aioclient_mock.clear_requests()
    aioclient_mock.get(
        "https://api.gbif.org/v2/species/match",
        params={"scientificName": "peace lily", "kingdom": "Plantae"},
        json={"diagnostics": {"matchType": "NONE"}},
    )
    aioclient_mock.get(
        "https://api.gbif.org/v1/species/search",
        json={
            "results": [
                {"kingdom": "Animalia", "canonicalName": "X"},
                {"kingdom": "Plantae", "canonicalName": "Spathiphyllum"},
            ]
        },
    )
    aioclient_mock.get(
        "https://api.gbif.org/v2/species/match",
        params={"scientificName": "Spathiphyllum", "kingdom": "Plantae"},
        json={
            "usage": {
                "key": 2869649,
                "name": "Spathiphyllum Schott",
                "canonicalName": "Spathiphyllum",
                "rank": "GENUS",
            },
            "diagnostics": {"matchType": "EXACT"},
        },
    )
    found = await match_name(session, "peace lily")
    assert found and found.canonical_name == "Spathiphyllum"

    aioclient_mock.clear_requests()
    aioclient_mock.get(
        "https://api.gbif.org/v2/species/match", json={"diagnostics": {"matchType": "NONE"}}
    )
    aioclient_mock.get("https://api.gbif.org/v1/species/search", json={"results": []})
    assert await match_name(session, "zzz") is None
    aioclient_mock.clear_requests()
    aioclient_mock.get("https://api.gbif.org/v2/species/match", status=503)
    with pytest.raises(GbifError):
        await match_name(session, "x")


async def test_openplantbook_token_search_detail(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    aioclient_mock.post(f"{OPB}/token/", json={"access_token": "t1", "expires_in": 86400})
    aioclient_mock.get(
        f"{OPB}/plant/search",
        json={
            "results": [
                {"pid": "ficus lyrata 'bambino'"},
                {"pid": "ficus lyrata", "display_pid": "Ficus lyrata"},
            ]
        },
    )
    aioclient_mock.get(
        f"{OPB}/plant/detail/ficus%20lyrata/",
        json={"pid": "ficus lyrata", "min_temp": 12, "max_temp": 32, "min_env_humid": 30},
    )
    aioclient_mock.get(f"{OPB}/plant/detail/missing/", status=404)
    client = OpenPlantbookClient(async_get_clientsession(hass), "id", "secret")
    hits = await client.search("Ficus lyrata", NOW)
    assert best_pid(hits, "Ficus lyrata") == "ficus lyrata"
    detail = await client.detail("ficus lyrata", NOW)
    assert detail and detail["min_temp"] == 12
    assert await client.detail("missing", NOW) is None
    # The token is reused until it nearly expires.
    await client.search("x", NOW + timedelta(hours=1))
    assert sum(1 for m, url, *_ in aioclient_mock.mock_calls if m == "POST") == 1
    await client.search("x", NOW + timedelta(hours=24))
    assert sum(1 for m, url, *_ in aioclient_mock.mock_calls if m == "POST") == 2

    layer = to_layer(detail)
    assert dict(layer.values) == {"temperature_min": 12, "temperature_max": 32}
    assert best_pid([], "x") is None
    assert best_pid([SearchHit("a 'b'", "A")], "a") == "a 'b'"


async def test_openplantbook_errors(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    client = OpenPlantbookClient(async_get_clientsession(hass), "id", "bad")
    aioclient_mock.post(f"{OPB}/token/", status=401)
    with pytest.raises(OpenPlantbookAuthError):
        await client.validate(NOW)
    aioclient_mock.clear_requests()
    aioclient_mock.post(f"{OPB}/token/", json={"access_token": "t"})
    aioclient_mock.get(f"{OPB}/plant/search", status=403)
    with pytest.raises(OpenPlantbookAuthError):
        await client.search("x", NOW)
    aioclient_mock.clear_requests()
    aioclient_mock.post(f"{OPB}/token/", status=500)
    with pytest.raises(OpenPlantbookError):
        await OpenPlantbookClient(async_get_clientsession(hass), "i", "s").validate(NOW)
