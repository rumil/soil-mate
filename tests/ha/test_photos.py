"""Species photos: OpenPlantbook lookup, download and the integration's cache (D-077, D-089)."""

from __future__ import annotations

import asyncio
import hashlib
from collections.abc import AsyncIterator, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from unittest.mock import Mock, patch

import aiohttp
import pytest
from freezegun.api import FrozenDateTimeFactory
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from pytest_homeassistant.common import MockConfigEntry, async_fire_time_changed
from pytest_homeassistant.test_util.aiohttp import AiohttpClientMocker
from pytest_homeassistant.typing import ClientSessionGenerator

from custom_components.soil_mate.knowledge.openplantbook import OpenPlantbookClient
from custom_components.soil_mate.knowledge.photos import (
    Photo,
    PhotoError,
    complete_image,
    download,
    find_photo,
    image_url,
)
from custom_components.soil_mate.store import KNOWLEDGE_VERSION

from .conftest import plant_subentry

OPB = "https://open.plantbook.io/api/v1"
CREDENTIALS = {"openplantbook_client_id": "id", "openplantbook_client_secret": "secret"}
IMAGE = "https://opb-img.plantbook.io/ficus%20lyrata.jpg"
# A plant record as OpenPlantbook gives it (only the fields used here; no author or licence).
DETAIL = {
    "pid": "ficus lyrata",
    "display_pid": "Ficus lyrata",
    "image_url": IMAGE,
    "image_source": "",
    "image_license": "",
}
JPEG = b"\xff\xd8\xff\xe0" + b"0" * 100 + b"\xff\xd9"
NOW = datetime(2026, 12, 2, tzinfo=UTC)


def mock_opb(
    aioclient_mock: AiohttpClientMocker,
    detail: dict[str, Any] | None = DETAIL,
    image: bool = True,
) -> None:
    aioclient_mock.post(f"{OPB}/token/", json={"access_token": "t", "expires_in": 86400})
    aioclient_mock.get(
        f"{OPB}/plant/search",
        json={
            "results": [
                {"pid": "ficus lyrata 'bambino'"},
                {"pid": "ficus lyrata", "display_pid": "Ficus lyrata"},
            ]
        },
    )
    aioclient_mock.get(f"{OPB}/plant/detail/ficus%20lyrata/", json=detail)
    if image:
        aioclient_mock.get(IMAGE, content=JPEG, headers={"content-type": "image/jpeg"})


def client(hass: HomeAssistant) -> OpenPlantbookClient:
    return OpenPlantbookClient(async_get_clientsession(hass), "id", "secret")


async def test_photo_of_the_species_record(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    mock_opb(aioclient_mock)
    assert await find_photo(client(hass), "Ficus lyrata", NOW) == ("ficus lyrata", IMAGE)
    # The species-level record, found by its scientific name; nothing else is sent.
    searched = [url for method, url, *_ in aioclient_mock.mock_calls if "search" in str(url)]
    assert [dict(url.query) for url in searched] == [{"alias": "Ficus lyrata", "limit": "20"}]
    photo = Photo("ficus lyrata", IMAGE, "image/jpeg")
    assert photo.source == "OpenPlantbook" and Photo.from_dict(photo.as_dict()) == photo


async def test_cached_record_is_used_without_a_search(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    assert await find_photo(client(hass), "Ficus lyrata", NOW, DETAIL) == ("ficus lyrata", IMAGE)
    assert aioclient_mock.call_count == 0


async def test_no_record_no_image_and_errors(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    mock_opb(aioclient_mock, detail=DETAIL | {"image_url": ""}, image=False)
    assert await find_photo(client(hass), "Ficus lyrata", NOW) is None
    aioclient_mock.clear_requests()
    aioclient_mock.post(f"{OPB}/token/", json={"access_token": "t", "expires_in": 86400})
    aioclient_mock.get(f"{OPB}/plant/search", json={"results": []})
    assert await find_photo(client(hass), "Nothing", NOW) is None
    aioclient_mock.clear_requests()
    aioclient_mock.post(f"{OPB}/token/", json={"access_token": "t", "expires_in": 86400})
    aioclient_mock.get(f"{OPB}/plant/search", status=503)
    with pytest.raises(PhotoError):
        await find_photo(client(hass), "Ficus lyrata", NOW)
    aioclient_mock.clear_requests()
    aioclient_mock.post(f"{OPB}/token/", status=401)
    with pytest.raises(PhotoError):
        await find_photo(client(hass), "Ficus lyrata", NOW)


SNAKE_IMAGE = "https://opb-img.plantbook.io/sansevieria%20trifasciata.jpg"
SNAKE = {"pid": "sansevieria trifasciata", "image_url": SNAKE_IMAGE}


def mock_snake_plant(aioclient_mock: AiohttpClientMocker) -> None:
    """OpenPlantbook keeps the snake plant under its earlier name only."""
    aioclient_mock.post(f"{OPB}/token/", json={"access_token": "t", "expires_in": 86400})
    aioclient_mock.get(
        f"{OPB}/plant/search", params={"alias": "Dracaena trifasciata"}, json={"results": []}
    )
    aioclient_mock.get(
        f"{OPB}/plant/search",
        params={"alias": "Sansevieria trifasciata"},
        json={"results": [{"pid": "sansevieria trifasciata"}]},
    )
    aioclient_mock.get(f"{OPB}/plant/detail/sansevieria%20trifasciata/", json=SNAKE)
    aioclient_mock.get(SNAKE_IMAGE, content=JPEG, headers={"content-type": "image/jpeg"})


def _aliases(aioclient_mock: AiohttpClientMocker) -> list[str]:
    return [url.query["alias"] for _m, url, *_ in aioclient_mock.mock_calls if "search" in str(url)]


async def test_photo_found_by_a_synonym(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    mock_snake_plant(aioclient_mock)
    found = await find_photo(
        client(hass), "Dracaena trifasciata", NOW, synonyms=("Sansevieria trifasciata",)
    )
    assert found == ("sansevieria trifasciata", SNAKE_IMAGE)
    assert _aliases(aioclient_mock) == ["Dracaena trifasciata", "Sansevieria trifasciata"]


async def test_synonyms_are_not_searched_when_the_name_has_a_photo(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    mock_opb(aioclient_mock)
    assert await find_photo(client(hass), "Ficus lyrata", NOW, synonyms=("Ficus pandurata",)) == (
        "ficus lyrata",
        IMAGE,
    )
    assert _aliases(aioclient_mock) == ["Ficus lyrata"]


def test_image_url_is_https_only() -> None:
    assert image_url(DETAIL) == IMAGE
    assert image_url({"image_url": "http://opb-img.plantbook.io/a.jpg"}) is None
    assert image_url({"image_url": "https:///a.jpg"}) is None
    assert image_url({"image_url": None}) is None and image_url(None) is None


async def test_download_checks_type_and_size(
    hass: HomeAssistant, aioclient_mock: AiohttpClientMocker
) -> None:
    session = async_get_clientsession(hass)
    aioclient_mock.get(IMAGE, content=JPEG, headers={"content-type": "image/jpeg"})
    assert await download(session, IMAGE) == (JPEG, "image/jpeg")
    aioclient_mock.clear_requests()
    aioclient_mock.get(IMAGE, content=b"<html>", headers={"content-type": "text/html"})
    with pytest.raises(PhotoError):
        await download(session, IMAGE)
    aioclient_mock.clear_requests()
    big = b"0" * 2_000_001
    aioclient_mock.get(IMAGE, content=big, headers={"content-type": "image/jpeg"})
    with pytest.raises(PhotoError):
        await download(session, IMAGE)
    aioclient_mock.clear_requests()
    aioclient_mock.get(IMAGE, exc=aiohttp.ClientError())
    with pytest.raises(PhotoError):
        await download(session, IMAGE)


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
    network = _Network(body, piece=13_646)
    assert await download(network, IMAGE) == (body, "image/jpeg")  # type: ignore[arg-type]


async def test_download_rejects_a_cut_off_image(hass: HomeAssistant) -> None:
    with pytest.raises(PhotoError):
        await download(_Network(JPEG[:-2], piece=10), IMAGE)  # type: ignore[arg-type]


def test_complete_images() -> None:
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 20 + b"IEND\xaeB`\x82"
    webp = b"RIFF" + (12).to_bytes(4, "little") + b"WEBP" + b"VP8 " + b"0000"
    assert complete_image(JPEG, "image/jpeg") and not complete_image(JPEG[:-2], "image/jpeg")
    assert complete_image(png, "image/png") and not complete_image(png[:-4], "image/png")
    assert complete_image(webp, "image/webp") and not complete_image(webp[:-1], "image/webp")
    assert not complete_image(b"", "image/jpeg") and not complete_image(JPEG, "image/gif")


# --- The integration: cache, static URL, status picture, toggles (D-077, D-089) ---

FILE = f"opb-{hashlib.sha256(b'ficus lyrata').hexdigest()[:16]}.jpg"
PHOTO_URL = f"/soil_mate/photos/{FILE}?v={hashlib.sha256(JPEG).hexdigest()[:10]}"


def _cache(tmp_path: Path) -> Path:
    return tmp_path / ".cache" / "soil_mate" / "photos"


async def _setup_ficus(
    hass: HomeAssistant,
    tmp_path: Path,
    make_entry: Callable[..., MockConfigEntry],
    options: dict[str, Any] | None = None,
    extra: dict[str, Any] | None = None,
    **plant: Any,
) -> MockConfigEntry:
    hass.config.config_dir = str(tmp_path)
    entry = make_entry(
        plant_subentry(
            "Fig",
            **(plant or {"species_id": "ficus_lyrata", "scientific_name": "Ficus lyrata"}),
            subentry_id="p1",
            extra=extra,
        ),
        options=CREDENTIALS if options is None else options,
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


async def _tick(hass: HomeAssistant, freezer: FrozenDateTimeFactory, delta: timedelta) -> None:
    freezer.tick(delta)
    async_fire_time_changed(hass)
    await hass.async_block_till_done(wait_background_tasks=True)


@pytest.mark.photo_requests
async def test_status_shows_the_cached_openplantbook_photo(
    hass: HomeAssistant,
    tmp_path: Path,
    make_entry: Callable[..., MockConfigEntry],
    aioclient_mock: AiohttpClientMocker,
    hass_client: ClientSessionGenerator,
) -> None:
    mock_opb(aioclient_mock)
    entry = await _setup_ficus(hass, tmp_path, make_entry)
    assert aioclient_mock.call_count == 4  # token, search, plant record, photo

    status = _status(hass)
    assert status.attributes["entity_picture"] == PHOTO_URL
    assert status.attributes["photo_source"] == "OpenPlantbook"
    assert not {"photo_author", "photo_license"} & set(status.attributes)
    assert (_cache(tmp_path) / FILE).read_bytes() == JPEG
    assert (await _get_status(hass))["photo"] == {"url": PHOTO_URL, "source": "OpenPlantbook"}

    # Served from a static path (cached by the browser, no state writes for a token).
    resp = await (await hass_client()).get(PHOTO_URL)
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
async def test_species_outside_the_library_uses_its_cached_record(
    hass: HomeAssistant,
    tmp_path: Path,
    make_entry: Callable[..., MockConfigEntry],
    aioclient_mock: AiohttpClientMocker,
    hass_storage: dict[str, Any],
) -> None:
    """The plant flow already stored the species' OpenPlantbook record: only the photo is
    downloaded."""
    aioclient_mock.get(IMAGE, content=JPEG, headers={"content-type": "image/jpeg"})
    hass.config.config_dir = str(tmp_path)
    entry = make_entry(
        plant_subentry("Fig", species_id=None, scientific_name="Ficus lyrata", subentry_id="p1"),
        options=CREDENTIALS,
    )
    hass_storage[f"soil_mate.{entry.entry_id}.knowledge"] = {
        "version": KNOWLEDGE_VERSION,
        "minor_version": 1,
        "key": f"soil_mate.{entry.entry_id}.knowledge",
        "data": {"items": {"ficus lyrata": {"fetched": NOW.isoformat(), "openplantbook": DETAIL}}},
    }
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert [str(url) for _m, url, *_ in aioclient_mock.mock_calls] == [IMAGE]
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
    mock_opb(aioclient_mock)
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
        await _tick(hass, freezer, timedelta(minutes=5))
    assert changes == []


@pytest.mark.photo_requests
@pytest.mark.parametrize(
    ("options", "extra"),
    [({}, None), (CREDENTIALS | {"photos": False}, None), (CREDENTIALS, {"photo": False})],
    ids=["no_openplantbook", "global_off", "plant_off"],
)
async def test_no_photos_without_openplantbook_or_when_off(
    hass: HomeAssistant,
    tmp_path: Path,
    make_entry: Callable[..., MockConfigEntry],
    aioclient_mock: AiohttpClientMocker,
    options: dict[str, Any],
    extra: dict[str, Any] | None,
) -> None:
    mock_opb(aioclient_mock)
    await _setup_ficus(hass, tmp_path, make_entry, options=options, extra=extra)
    assert aioclient_mock.call_count == 0
    assert "entity_picture" not in _status(hass).attributes
    assert (await _get_status(hass))["photo"] is None
    assert er.async_get(hass).async_get_entity_id("image", "soil_mate", "p1_photo") is None


@pytest.mark.photo_requests
async def test_commons_photos_of_09_are_removed(
    hass: HomeAssistant,
    tmp_path: Path,
    make_entry: Callable[..., MockConfigEntry],
    aioclient_mock: AiohttpClientMocker,
) -> None:
    """0.10 shows only OpenPlantbook photos; the Commons files and records go (also without
    OpenPlantbook, where no photo is shown at all)."""
    hass.config.config_dir = str(tmp_path)
    _cache(tmp_path).mkdir(parents=True)
    (_cache(tmp_path) / "5361899.jpg").write_bytes(JPEG)
    entry = make_entry(
        plant_subentry(
            "Fig", species_id="ficus_lyrata", scientific_name="Ficus lyrata", subentry_id="p1"
        ),
    )
    with patch(
        "custom_components.soil_mate.store.KnowledgeCache.async_load",
        autospec=True,
        side_effect=lambda cache: setattr(
            cache, "items", {"photo:5361899": {"photo": {"file": "x.jpg"}}, "ficus lyrata": {}}
        ),
    ):
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done(wait_background_tasks=True)
    assert list(_cache(tmp_path).iterdir()) == []
    assert entry.runtime_data.manager.knowledge.items == {"ficus lyrata": {}}
    assert "entity_picture" not in _status(hass).attributes
    assert aioclient_mock.call_count == 0


@pytest.mark.photo_requests
async def test_lost_or_cut_off_file_is_fetched_again(
    hass: HomeAssistant,
    tmp_path: Path,
    make_entry: Callable[..., MockConfigEntry],
    aioclient_mock: AiohttpClientMocker,
) -> None:
    mock_opb(aioclient_mock)
    entry = await _setup_ficus(hass, tmp_path, make_entry)
    (_cache(tmp_path) / FILE).unlink()
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert aioclient_mock.call_count == 8
    assert _status(hass).attributes["entity_picture"] == PHOTO_URL

    (_cache(tmp_path) / FILE).write_bytes(JPEG[:40])
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert aioclient_mock.call_count == 12
    assert (_cache(tmp_path) / FILE).read_bytes() == JPEG
    assert (await _get_status(hass))["photo"]["url"] == PHOTO_URL


@pytest.mark.photo_requests
async def test_failed_lookup_is_retried_later(
    hass: HomeAssistant,
    tmp_path: Path,
    make_entry: Callable[..., MockConfigEntry],
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
) -> None:
    aioclient_mock.post(f"{OPB}/token/", json={"access_token": "t", "expires_in": 86400})
    aioclient_mock.get(f"{OPB}/plant/search", status=503)
    await _setup_ficus(hass, tmp_path, make_entry)
    assert aioclient_mock.call_count == 2
    assert "entity_picture" not in _status(hass).attributes

    aioclient_mock.clear_requests()
    mock_opb(aioclient_mock)
    await _tick(hass, freezer, timedelta(hours=6, minutes=1))
    assert _status(hass).attributes["entity_picture"] == PHOTO_URL


@pytest.mark.photo_requests
async def test_species_without_photo_is_asked_again_after_a_month(
    hass: HomeAssistant,
    tmp_path: Path,
    make_entry: Callable[..., MockConfigEntry],
    aioclient_mock: AiohttpClientMocker,
    freezer: FrozenDateTimeFactory,
) -> None:
    mock_opb(aioclient_mock, detail=DETAIL | {"image_url": ""}, image=False)
    await _setup_ficus(hass, tmp_path, make_entry)
    assert aioclient_mock.call_count == 3  # token, search, plant record
    await _tick(hass, freezer, timedelta(hours=7))
    assert aioclient_mock.call_count == 3
    assert "entity_picture" not in _status(hass).attributes

    aioclient_mock.clear_requests()
    mock_opb(aioclient_mock)
    await _tick(hass, freezer, timedelta(days=30))
    assert _status(hass).attributes["entity_picture"] == PHOTO_URL


@pytest.mark.photo_requests
async def test_species_without_photo_is_asked_again_by_its_synonyms(
    hass: HomeAssistant,
    tmp_path: Path,
    make_entry: Callable[..., MockConfigEntry],
    aioclient_mock: AiohttpClientMocker,
    hass_storage: dict[str, Any],
) -> None:
    """A snake plant found without a photo before 0.16 (searched by its current name only) is
    looked up again at once by its earlier name; then it is not asked again."""
    mock_snake_plant(aioclient_mock)
    hass.config.config_dir = str(tmp_path)
    entry = make_entry(
        plant_subentry(
            "Snake",
            species_id="dracaena_trifasciata",
            scientific_name="Dracaena trifasciata",
            subentry_id="p1",
        ),
        options=CREDENTIALS,
    )
    hass_storage[f"soil_mate.{entry.entry_id}.knowledge"] = {
        "version": KNOWLEDGE_VERSION,
        "minor_version": 1,
        "key": f"soil_mate.{entry.entry_id}.knowledge",
        "data": {
            "items": {"photo:opb:dracaena trifasciata": {"fetched": NOW.isoformat(), "photo": None}}
        },
    }
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _aliases(aioclient_mock) == ["Dracaena trifasciata", "Sansevieria trifasciata"]
    file = f"opb-{hashlib.sha256(b'dracaena trifasciata').hexdigest()[:16]}.jpg"
    assert _status(hass).attributes["entity_picture"].startswith(f"/soil_mate/photos/{file}?v=")

    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(_aliases(aioclient_mock)) == 2


@pytest.mark.photo_requests
async def test_species_searched_by_all_its_names_waits_a_month(
    hass: HomeAssistant,
    tmp_path: Path,
    make_entry: Callable[..., MockConfigEntry],
    aioclient_mock: AiohttpClientMocker,
) -> None:
    aioclient_mock.post(f"{OPB}/token/", json={"access_token": "t", "expires_in": 86400})
    aioclient_mock.get(f"{OPB}/plant/search", json={"results": []})
    hass.config.config_dir = str(tmp_path)
    entry = make_entry(
        plant_subentry(
            "Snake",
            species_id="dracaena_trifasciata",
            scientific_name="Dracaena trifasciata",
            subentry_id="p1",
        ),
        options=CREDENTIALS,
    )
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert _aliases(aioclient_mock) == ["Dracaena trifasciata", "Sansevieria trifasciata"]
    assert await hass.config_entries.async_reload(entry.entry_id)
    await hass.async_block_till_done(wait_background_tasks=True)
    assert len(_aliases(aioclient_mock)) == 2
    assert "entity_picture" not in _status(hass).attributes
