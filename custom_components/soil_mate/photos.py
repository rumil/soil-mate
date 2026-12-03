"""Species photos in Home Assistant: local cache, a static URL and fetching in the background (D-077).

Each species' photo is downloaded once from OpenPlantbook (D-089) into Home Assistant's cache
directory (not part of backups) and served from a static path, so the status entity's picture has
a stable URL that causes no state writes. What was found (or that nothing was) is kept in the
knowledge cache with the fetch time and the names searched; a failed request is retried later, a
species without a photo is asked again after a month, or at once when its synonyms change. A file
lost with the cache is fetched again.
"""

from __future__ import annotations

import asyncio
import hashlib
import logging
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any, Final

from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .knowledge.openplantbook import OpenPlantbookClient
from .knowledge.photos import MIMES, Photo, PhotoError, complete_image, download, find_photo
from .store import KnowledgeCache

_LOGGER = logging.getLogger(__name__)

URL_PATH: Final = f"/{DOMAIN}/photos"
DATA_STATIC: Final = f"{DOMAIN}_photo_path"  # the static path is registered once per run
MIME_OF: Final = {extension: mime for mime, extension in MIMES.items()}
PREFIX: Final = (
    "opb-"  # cached OpenPlantbook photos; other files (Commons, before 0.10) are deleted
)
RECHECK: Final = timedelta(days=30)  # a species without a photo is asked again after this


def _version(body: bytes) -> str:
    """A short fingerprint of the file for its URL: browsers keep a photo for a month, so a new
    file must get a new URL (v0.8.0 cached cut-off photos)."""
    return hashlib.sha256(body).hexdigest()[:10]


@dataclass(frozen=True, slots=True)
class StoredPhoto:
    """A cached photo: where it is served from and where it comes from."""

    photo: Photo
    url: str
    path: Path
    fetched: datetime


def _key(name: str) -> str:
    return f"photo:opb:{name.casefold()}"


def _file(name: str, photo: Photo) -> str:
    digest = hashlib.sha256(name.casefold().encode()).hexdigest()[:16]
    return f"{PREFIX}{digest}.{photo.extension}"


def _searched(name: str, synonyms: Sequence[str]) -> list[str]:
    """The names a species' photo is searched by, as kept with the result."""
    return [name, *synonyms]


def _old_key(key: str) -> bool:
    """Knowledge entries of the Commons photos (by GBIF key, before 0.10)."""
    return key.startswith("photo:") and key.removeprefix("photo:").isdigit()


class PlantPhotos:
    """Cached species photos, by scientific name."""

    def __init__(self, hass: HomeAssistant, knowledge: KnowledgeCache) -> None:
        self._hass = hass
        self._knowledge = knowledge
        self.directory = Path(hass.config.cache_path(DOMAIN, "photos"))
        self._present: dict[str, str] = {}  # cached file -> version
        self._lock = asyncio.Lock()

    async def async_load(self) -> None:
        """Find the cached files and serve the directory (once per Home Assistant run).

        A file that is not a whole image (v0.8.0 saved cut-off photos) or not from OpenPlantbook
        (the Commons photos before 0.10) is deleted.
        """
        self._present = await self._hass.async_add_executor_job(self._scan)
        self._knowledge.async_drop([k for k in self._knowledge.items if _old_key(k)])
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
            if not path.name.startswith(PREFIX):
                _LOGGER.debug("Deleting %s, a photo from an earlier source", path.name)
                path.unlink()
            elif complete_image(body, MIME_OF.get(path.suffix.removeprefix("."), "")):
                present[path.name] = _version(body)
            else:
                _LOGGER.info("Species photo %s is incomplete and will be fetched again", path.name)
                path.unlink()
        return present

    def get(self, name: str) -> StoredPhoto | None:
        """The cached photo of a species, if one was found and its file is there."""
        record = self._knowledge.get(_key(name))
        if not record or not record.get("photo"):
            return None
        photo = Photo.from_dict(record["photo"])
        file = _file(name, photo)
        if (version := self._present.get(file)) is None:
            return None
        return StoredPhoto(
            photo,
            f"{URL_PATH}/{file}?v={version}",
            self.directory / file,
            dt_util.parse_datetime(str(record.get("fetched"))) or dt_util.utcnow(),
        )

    def missing(
        self,
        names: set[str],
        now: datetime,
        synonyms: Mapping[str, Sequence[str]] | None = None,
    ) -> list[str]:
        """Species never looked up, whose photo file is gone (e.g. after a restore), or that had
        no photo a month ago or when it was searched by other names (synonyms added since)."""
        result = []
        for name in sorted(names):
            record = self._knowledge.get(_key(name))
            if record is None:
                result.append(name)
            elif record.get("photo"):
                if self.get(name) is None:
                    result.append(name)
            else:
                fetched = dt_util.parse_datetime(str(record.get("fetched")))
                searched = record.get("names", [name])
                if (
                    fetched is None
                    or now - fetched >= RECHECK
                    or searched != _searched(name, (synonyms or {}).get(name, ()))
                ):
                    result.append(name)
        return result

    async def async_fetch(
        self,
        client: OpenPlantbookClient,
        wanted: Mapping[str, Mapping[str, Any] | None],
        synonyms: Mapping[str, Sequence[str]] | None = None,
    ) -> set[str]:
        """Look up the missing species (scientific name -> plant record already cached, if any;
        library species also by their synonyms); returns the names that now have a photo."""
        found: set[str] = set()
        synonyms = synonyms or {}
        async with self._lock:
            session = async_get_clientsession(self._hass)
            now = dt_util.utcnow()
            for name in self.missing(set(wanted), now, synonyms):
                photo = None
                others = tuple(synonyms.get(name, ()))
                try:
                    hit = await find_photo(client, name, now, wanted[name], others)
                    if hit is not None:
                        body, mime = await download(session, hit[1])
                        photo = Photo(hit[0], hit[1], mime)
                        file = _file(name, photo)
                        await self._hass.async_add_executor_job(self._write, file, body)
                        self._present[file] = _version(body)
                        found.add(name)
                except PhotoError as err:
                    _LOGGER.debug("No photo for %s yet: %s", name, err)
                    continue  # tried again later
                self._knowledge.async_put(
                    _key(name),
                    {
                        "fetched": now.isoformat(),
                        "photo": photo.as_dict() if photo else None,
                        "names": _searched(name, others),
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
