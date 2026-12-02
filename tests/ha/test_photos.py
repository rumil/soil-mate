"""Species photos: Wikidata and Commons client (recorded answers) and the integration (D-076, D-077)."""

from __future__ import annotations

import asyncio
import hashlib
import json
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import timedelta
from pathlib import Path
from typing import Any
from unittest.mock import Mock

import aiohttp
import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker
from pytest_homeassistant.typing import ClientSessionGenerator

from custom_components.soil_mate.knowledge.photos import (
    COMMONS,
    WIKIDATA,
    Photo,
    PhotoError,
    complete_image,
    download,
    find_photo,
    free_licence,
    plain_text,
)

from .conftest import plant_subentry

FIXTURES = Path(__file__).parent.parent / "fixtures" / "photos"
# GBIF key, Wikidata item, Commons file
SPECIES = {
    "ficus_lyrata": (5361899, "Q1498748", "Ficus lyrata (Árbol lira) (14394247887).jpg"),
    "monstera_deliciosa": (2868241, "Q161077", "Monstera deliciosa2.jpg"),
    "streptocarpus_ionanthus": (6710927, "Q50870323", "Potted African violet.jpg"),
}
JPEG = b"\xff\xd8\xff\xe0" + b"0" * 100 + b"\xff\xd9"


def fixture(name: str) -> Any:
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def search_params(gbif_key: int) -> dict[str, str]:
    return {
        "action": "query",
        "list": "search",
        "srsearch": f"haswbstatement:P846={gbif_key}",
        "srlimit": "5",
        "srprop": "",
        "format": "json",
        "formatversion": "2",
    }


def claims_params(item: str) -> dict[str, str]:
    return {
        "action": "wbgetclaims",
        "entity": item,
        "property": "P18",
        "format": "json",
        "formatversion": "2",
    }


def commons_params(file: str) -> dict[str, str]:
    return {
        "action": "query",
        "titles": f"File:{file}",
        "prop": "imageinfo",
        "iiprop": "url|extmetadata|mime",
        "iiurlwidth": "500",
        "iiextmetadatafilter": "LicenseShortName|License|LicenseUrl|Artist",
        "format": "json",
        "formatversion": "2",
    }


def mock_species(
    aioclient_mock: AiohttpClientMocker, species: str, commons: Any | None = None
) -> None:
    """Recorded answers (trimmed, read 2026-12-02) for one species."""
    key, item, file = SPECIES[species]
    aioclient_mock.get(
        WIKIDATA, params=search_params(key), json=fixture(f"wikidata_search_{key}.json")
    )
    aioclient_mock.get(
        WIKIDATA, params=claims_params(item), json=fixture(f"wikidata_claims_{item}.json")
    )
    aioclient_mock.get(
        COMMONS,
        params=commons_params(file),
        json=commons if commons is not None else fixture(f"commons_{species}.json"),
    )


async def test_photo_with_author_and_licence(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    mock_species(aioclient_mock, "ficus_lyrata")
    photo = await find_photo(async_get_clientsession(hass), 5361899)
    assert photo is not None
    assert photo.file == "Ficus lyrata (Árbol lira) (14394247887).jpg"
    assert photo.license == "CC BY-SA 2.0" and photo.mime == "image/jpeg"
    assert photo.author == "Alejandro Bayer Tamayo from Armenia, Colombia"
    assert photo.license_url == "https://creativecommons.org/licenses/by-sa/2.0"
    assert photo.source_url.startswith("https://commons.wikimedia.org/wiki/File:Ficus_lyrata")
    assert "/500px-" in photo.url
    assert Photo.from_dict(photo.as_dict()) == photo
    # Only the GBIF key and the file name leave the house, with a descriptive User-Agent.
    for _method, url, _data, headers in aioclient_mock.mock_calls:
        assert headers["User-Agent"].startswith("SoilMate")
        assert set(url.query) <= set(search_params(0)) | set(claims_params("")) | set(
            commons_params("")
        )


async def test_photo_without_author(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    mock_species(aioclient_mock, "monstera_deliciosa")
    photo = await find_photo(async_get_clientsession(hass), 2868241)
    assert photo is not None and photo.author is None and photo.license == "CC BY-SA 3.0"


async def test_non_free_licence_gives_no_photo(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    answer = fixture("commons_streptocarpus_ionanthus.json")
    meta = answer["query"]["pages"][0]["imageinfo"][0]["extmetadata"]
    meta["License"]["value"] = "cc-by-nc-sa-4.0"
    mock_species(aioclient_mock, "streptocarpus_ionanthus", commons=answer)
    assert await find_photo(async_get_clientsession(hass), 6710927) is None


async def test_no_item_and_errors(hass: HomeAssistant, aioclient_mock: AiohttpClientMocker) -> None:
    session = async_get_clientsession(hass)
    aioclient_mock.get(WIKIDATA, params=search_params(1), json={"query": {"search": []}})
    assert await find_photo(session, 1) is None
    aioclient_mock.get(WIKIDATA, params=search_params(2), status=503)
    with pytest.raises(PhotoError):
        await find_photo(session, 2)
    aioclient_mock.get(WIKIDATA, params=search_params(3), exc=aiohttp.ClientError())
    with pytest.raises(PhotoError):
        await find_photo(session, 3)
    aioclient_mock.get(WIKIDATA, params=search_params(4), json={"error": {"code": "x"}})
    with pytest.raises(PhotoError):
        await find_photo(session, 4)


async def test_download_checks_type_and_size(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    session = async_get_clientsession(hass)
    photo = Photo("a.jpg", "https://upload.example/a.jpg", "image/jpeg", "CC0", "https://c/a")
    aioclient_mock.get(photo.url, content=JPEG, headers={"content-type": "image/jpeg"})
    assert await download(session, photo) == JPEG
    aioclient_mock.clear_requests()
    aioclient_mock.get(photo.url, content=b"<html>", headers={"content-type": "text/html"})
    with pytest.raises(PhotoError):
        await download(session, photo)
    aioclient_mock.clear_requests()
    big = b"0" * 2_000_001
    aioclient_mock.get(photo.url, content=big, headers={"content-type": "image/jpeg"})
    with pytest.raises(PhotoError):
        await download(session, photo)


class _Network:
    """A response body that arrives in pieces over time, as from a real server (the test
    client of Home Assistant hands over the whole body at once, which hid the v0.8.0 bug)."""

    def __init__(self, body: bytes, piece: int) -> None:
        self.body, self.piece = body, piece
        self.content_type = "image/jpeg"
        self.content = aiohttp.StreamReader(
            Mock(_reading_paused=False),
            limit=2**16,
            loop=asyncio.get_running_loop(),
        )

    def raise_for_status(self) -> None:
        return None

    async def send(self) -> None:
        for start in range(0, len(self.body), self.piece):
            self.content.feed_data(self.body[start : start + self.piece])
            await asyncio.sleep(0)
        self.content.feed_eof()

    @asynccontextmanager
    async def get(self, *_args: Any, **_kwargs: Any) -> AsyncIterator[_Network]:
        sending = asyncio.create_task(self.send())
        await asyncio.sleep(0)  # the first piece has arrived, the rest is on its way
        yield self
        await sending


async def test_download_reads_the_whole_body_in_pieces(hass: HomeAssistant) -> None:
    """v0.8.0 kept only the first piece (13.6 KB of a 67.6 KB thumbnail)."""
    body = b"\xff\xd8\xff\xe0" + bytes(range(256)) * 260 + b"\xff\xd9"
    photo = Photo("a.jpg", "https://upload.example/a.jpg", "image/jpeg", "CC0", "https://c/a")
    network = _Network(body, piece=13_646)
    assert await download(network, photo) == body  # type: ignore[arg-type]


async def test_download_rejects_a_cut_off_image(hass: HomeAssistant) -> None:
    photo = Photo("a.jpg", "https://upload.example/a.jpg", "image/jpeg", "CC0", "https://c/a")
    with pytest.raises(PhotoError):
        await download(_Network(JPEG[:-2], piece=10), photo)  # type: ignore[arg-type]


def test_complete_images() -> None:
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 20 + b"IEND\xaeB`\x82"
    webp = b"RIFF" + (12).to_bytes(4, "little") + b"WEBP" + b"VP8 " + b"0000"
    assert complete_image(JPEG, "image/jpeg") and not complete_image(JPEG[:-2], "image/jpeg")
    assert complete_image(png, "image/png") and not complete_image(png[:-4], "image/png")
    assert complete_image(webp, "image/webp") and not complete_image(webp[:-1], "image/webp")
    assert not complete_image(b"", "image/jpeg") and not complete_image(JPEG, "image/gif")


@pytest.mark.parametrize(
    ("code", "free"),
    [
        ("cc0", True),
        ("pd", True),
        ("pd-old-70", True),
        ("cc-by-4.0", True),
        ("cc-by-sa-3.0-de", True),
        ("CC-BY-SA-2.0", True),
        ("cc-by-nc-4.0", False),
        ("cc-by-nd-4.0", False),
        ("cc-by-nc-sa-2.0", False),
        ("gfdl", False),
        ("", False),
        (None, False),
    ],
)
def test_free_licences(code: str | None, free: bool) -> None:
    assert free_licence(code) is free


def test_plain_text() -> None:
    assert plain_text('<a href="x">Jane&nbsp;Doe</a>  (own work)') == "Jane Doe (own work)"
    assert plain_text("") is None and plain_text("<br>") is None


# --- The integration: cache, static URL, status picture, toggles (D-077) ---

PHOTO_URL = f"/soil_mate/photos/5361899.jpg?v={hashlib.sha256(JPEG).hexdigest()[:10]}"


def thumbnail(species: str) -> str:
    answer = fixture(f"commons_{species}.json")
    return str(answer["query"]["pages"][0]["imageinfo"][0]["thumburl"])


def mock_ficus(aioclient_mock: AiohttpClientMocker) -> None:
    mock_species(aioclient_mock, "ficus_lyrata")
    aioclient_mock.get(
        thumbnail("ficus_lyrata"), content=JPEG, headers={"content-type": "image/jpeg"}
    )


async def _setup_ficus(
    hass: HomeAssistant,
    tmp_path: Path,
    make_entry: Callable[..., MockConfigEntry],
    options: dict[str, Any] | None = None,
    extra: dict[str, Any] | None = None,
) -> MockConfigEntry:
    hass.config.config_dir = str(tmp_path)
    entry = make_entry(
        plant_subentry(
            "Fig",
            species_id="ficus_lyrata",
            scientific_name="Ficus lyrata",
            subentry_id="p1",
            extra=extra,
        ),
        options=options,
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    return entry


def _status(hass: HomeAssistant) -> Any:
    entity_id = er.async_get(hass).async_get_entity_id("sensor", "soil_mate", "p1_status")
    assert entity_id
    return hass.states.get(entity_id)


async def _get_status(hass: HomeAssistant) -> dict[str, Any]:
    response = await hass.services.async_call(
        "soil_mate", "get_status", {}, blocking=True, return_response=True
    )
    return response["plants"][0]  # type: ignore[index]


@pytest.mark.photo_requests
async def test_status_shows_the_cached_species_photo(
    hass: HomeAssistant,
    tmp_path: Path,
    make_entry: Callable[..., MockConfigEntry],
    aioclient_mock: AiohttpClientMocker,
    hass_client: ClientSessionGenerator,
) -> None:
    mock_ficus(aioclient_mock)
    entry = await _setup_ficus(hass, tmp_path, make_entry)
    assert aioclient_mock.call_count == 4  # search, claims, file info, thumbnail

    status = _status(hass)
    assert status.attributes["entity_picture"] == PHOTO_URL
    assert status.attributes["photo_license"] == "CC BY-SA 2.0"
    assert status.attributes["photo_author"] == "Alejandro Bayer Tamayo from Armenia, Colombia"
    assert status.attributes["photo_source"].startswith("https://commons.wikimedia.org/wiki/")
    assert (tmp_path / ".cache" / "soil_mate" / "photos" / "5361899.jpg").read_bytes() == JPEG
    photo = (await _get_status(hass))["photo"]
    assert photo["url"] == PHOTO_URL and photo["license"] == "CC BY-SA 2.0"

    # Served from a static path (cached by the browser, no state writes for a token).
    client = await hass_client()
    resp = await client.get(PHOTO_URL)
    assert resp.status == 200 and await resp.read() == JPEG

    # The image entity exists on the device but is off by default (it rewrites its token often).
    image = er.async_get(hass).async_get_entity_id("image", "soil_mate", "p1_photo")
    assert (
        image
        and er.async_get(hass).async_get(image).disabled_by is er.RegistryEntryDisabler.INTEGRATION
    )

    # Fetched once: a reload or restart asks nothing again.
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert aioclient_mock.call_count == 4
    assert _status(hass).attributes["entity_picture"] == PHOTO_URL


@pytest.mark.photo_requests
async def test_photo_causes_no_state_changes(
    hass: HomeAssistant,
    tmp_path: Path,
    make_entry: Callable[..., MockConfigEntry],
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
) -> None:
    """Recorder budget (about 50 state changes per plant a day): a photo adds none."""
    mock_ficus(aioclient_mock)
    entry = await _setup_ficus(hass, tmp_path, make_entry)
    plant_entities = {
        e.entity_id
        for e in er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)
        if e.config_subentry_id == "p1"
    }
    changes: list[str] = []
    hass.bus.async_listen(
        "state_changed",
        lambda event: (
            changes.append(event.data["entity_id"])
            if event.data["entity_id"] in plant_entities
            else None
        ),
    )
    for _ in range(24):
        freezer.tick(timedelta(minutes=5))
        async_fire_time_changed(hass)
        await hass.async_block_till_done(wait_background_tasks=True)
    assert changes == []


@pytest.mark.photo_requests
@pytest.mark.parametrize(
    ("options", "extra"),
    [({"photos": False}, None), (None, {"photo": False})],
    ids=["global_off", "plant_off"],
)
async def test_photos_can_be_turned_off(
    hass: HomeAssistant,
    tmp_path: Path,
    make_entry: Callable[..., MockConfigEntry],
    aioclient_mock: AiohttpClientMocker,
    options: dict[str, Any] | None,
    extra: dict[str, Any] | None,
) -> None:
    mock_ficus(aioclient_mock)
    await _setup_ficus(hass, tmp_path, make_entry, options=options, extra=extra)
    assert aioclient_mock.call_count == 0
    assert "entity_picture" not in _status(hass).attributes
    assert (await _get_status(hass))["photo"] is None
    assert er.async_get(hass).async_get_entity_id("image", "soil_mate", "p1_photo") is None


@pytest.mark.photo_requests
async def test_lost_file_is_fetched_again(
    hass: HomeAssistant,
    tmp_path: Path,
    make_entry: Callable[..., MockConfigEntry],
    aioclient_mock: AiohttpClientMocker,
) -> None:
    mock_ficus(aioclient_mock)
    entry = await _setup_ficus(hass, tmp_path, make_entry)
    (tmp_path / ".cache" / "soil_mate" / "photos" / "5361899.jpg").unlink()
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert aioclient_mock.call_count == 8
    assert _status(hass).attributes["entity_picture"] == PHOTO_URL


@pytest.mark.photo_requests
async def test_cut_off_file_from_080_is_fetched_again_under_a_new_url(
    hass: HomeAssistant,
    tmp_path: Path,
    make_entry: Callable[..., MockConfigEntry],
    aioclient_mock: AiohttpClientMocker,
) -> None:
    """v0.8.0 saved the first ~14 KB of each photo; browsers keep a photo URL for a month."""
    mock_ficus(aioclient_mock)
    entry = await _setup_ficus(hass, tmp_path, make_entry)
    cached = tmp_path / ".cache" / "soil_mate" / "photos" / "5361899.jpg"
    cached.write_bytes(JPEG[:40])  # what 0.8.0 left behind
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert aioclient_mock.call_count == 8  # looked up and downloaded again
    assert cached.read_bytes() == JPEG
    assert _status(hass).attributes["entity_picture"] == PHOTO_URL
    assert (await _get_status(hass))["photo"]["url"] == PHOTO_URL


@pytest.mark.photo_requests
async def test_failed_lookup_is_retried_later(
    hass: HomeAssistant,
    tmp_path: Path,
    make_entry: Callable[..., MockConfigEntry],
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
) -> None:
    aioclient_mock.get(WIKIDATA, params=search_params(5361899), status=503)
    await _setup_ficus(hass, tmp_path, make_entry)
    assert aioclient_mock.call_count == 1
    assert "entity_picture" not in _status(hass).attributes

    aioclient_mock.clear_requests()
    mock_ficus(aioclient_mock)
    freezer.tick(timedelta(hours=6, minutes=1))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _status(hass).attributes["entity_picture"] == PHOTO_URL


@pytest.mark.photo_requests
async def test_species_without_photo_is_not_asked_again(
    hass: HomeAssistant,
    tmp_path: Path,
    make_entry: Callable[..., MockConfigEntry],
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
) -> None:
    aioclient_mock.get(WIKIDATA, params=search_params(5361899), json={"query": {"search": []}})
    await _setup_ficus(hass, tmp_path, make_entry)
    freezer.tick(timedelta(hours=7))
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert aioclient_mock.call_count == 1
    assert "entity_picture" not in _status(hass).attributes
