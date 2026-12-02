"""Species photos in Home Assistant: local cache, a static URL and fetching in the background (D-077).

Each species' thumbnail is downloaded once into Home Assistant's cache directory (not part of
backups) and served from a static path, so the status entity's picture has a stable URL that
causes no state writes. What was found (or that nothing was) is kept in the knowledge cache with
the fetch time; a failed request is retried later. A file lost with the cache is fetched again.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Final

from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .knowledge.photos import MIMES, Photo, PhotoError, complete_image, download, find_photo
from .store import KnowledgeCache

_LOGGER = logging.getLogger(__name__)

URL_PATH: Final = f"/{DOMAIN}/photos"
DATA_STATIC: Final = f"{DOMAIN}_photo_path"  # the static path is registered once per run
MIME_OF: Final = {extension: mime for mime, extension in MIMES.items()}


def _version(body: bytes) -> str:
    """A short fingerprint of the file for its URL: browsers keep a photo for a month, so a new
    file must get a new URL (v0.8.0 cached cut-off photos)."""
    return hashlib.sha256(body).hexdigest()[:10]


@dataclass(frozen=True, slots=True)
class StoredPhoto:
    """A cached photo: where it is served from and what its licence asks to show."""

    photo: Photo
    url: str
    path: Path
    fetched: datetime


def _key(gbif_key: int) -> str:
    return f"photo:{gbif_key}"


class PlantPhotos:
    """Cached species photos, by GBIF key."""

    def __init__(self, hass: HomeAssistant, knowledge: KnowledgeCache) -> None:
        self._hass = hass
        self._knowledge = knowledge
        self.directory = Path(hass.config.cache_path(DOMAIN, "photos"))
        self._present: dict[str, str] = {}  # cached file -> version
        self._lock = asyncio.Lock()

    async def async_load(self) -> None:
        """Find the cached files and serve the directory (once per Home Assistant run).

        A file that is not a whole image (v0.8.0 saved cut-off photos) is deleted, so it is
        fetched again.
        """
        self._present = await self._hass.async_add_executor_job(self._scan)
        if not self._hass.data.get(DATA_STATIC):
            await self._hass.http.async_register_static_paths(
                [StaticPathConfig(URL_PATH, str(self.directory), cache_headers=True)]
            )
            self._hass.data[DATA_STATIC] = True

    def _scan(self) -> dict[str, str]:
        self.directory.mkdir(parents=True, exist_ok=True)
        present: dict[str, str] = {}
        for path in self.directory.iterdir():
            if not path.is_file() or path.name.startswith("."):
                continue
            body = path.read_bytes()
            if complete_image(body, MIME_OF.get(path.suffix.removeprefix("."), "")):
                present[path.name] = _version(body)
            else:
                _LOGGER.info("Species photo %s is incomplete and will be fetched again", path.name)
                path.unlink()
        return present

    def get(self, gbif_key: int) -> StoredPhoto | None:
        """The cached photo of a species, if one was found and its file is there."""
        record = self._knowledge.get(_key(gbif_key))
        if not record or not record.get("photo"):
            return None
        photo = Photo.from_dict(record["photo"])
        name = f"{gbif_key}.{photo.extension}"
        if (version := self._present.get(name)) is None:
            return None
        return StoredPhoto(
            photo,
            f"{URL_PATH}/{name}?v={version}",
            self.directory / name,
            dt_util.parse_datetime(str(record.get("fetched"))) or dt_util.utcnow(),
        )

    def missing(self, gbif_keys: set[int]) -> list[int]:
        """Species never looked up, or whose photo file is gone (e.g. after a restore)."""
        result = []
        for key in sorted(gbif_keys):
            record = self._knowledge.get(_key(key))
            if record is None or (record.get("photo") and self.get(key) is None):
                result.append(key)
        return result

    async def async_fetch(self, gbif_keys: set[int]) -> set[int]:
        """Look up the missing species; returns the keys that now have a photo."""
        found: set[int] = set()
        async with self._lock:
            session = async_get_clientsession(self._hass)
            for key in self.missing(gbif_keys):
                try:
                    photo = await find_photo(session, key)
                    if photo is not None:
                        body = await download(session, photo)
                        name = f"{key}.{photo.extension}"
                        await self._hass.async_add_executor_job(self._write, name, body)
                        self._present[name] = _version(body)
                        found.add(key)
                except PhotoError as err:
                    _LOGGER.debug("No photo for GBIF key %s yet: %s", key, err)
                    continue  # tried again later
                self._knowledge.async_put(
                    _key(key),
                    {
                        "fetched": dt_util.utcnow().isoformat(),
                        "photo": photo.as_dict() if photo else None,
                    },
                )
        return found

    def _write(self, name: str, body: bytes) -> None:
        self.directory.mkdir(parents=True, exist_ok=True)
        temporary = self.directory / f".{name}.part"
        temporary.write_bytes(body)
        temporary.replace(self.directory / name)

    async def async_read(self, stored: StoredPhoto) -> bytes | None:
        """The cached file's bytes (for the image entity)."""

        def read() -> bytes | None:
            try:
                return stored.path.read_bytes()
            except OSError:
                return None

        return await self._hass.async_add_executor_job(read)
