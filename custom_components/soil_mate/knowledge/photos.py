"""Species photos from OpenPlantbook (D-089; Wikimedia Commons was the source before, D-076).

Photos are shown only when the user has set up OpenPlantbook: its plant record names the photo
(``image_url``). OpenPlantbook gives no author or licence for its photos, so the source shown with
them is "OpenPlantbook". The photo is downloaded once and cached by the integration.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import asdict, dataclass, fields
from datetime import datetime
from typing import Any, Final
from urllib.parse import urlsplit

import aiohttp

from .openplantbook import OpenPlantbookClient, OpenPlantbookError, best_pid

SOURCE: Final = "OpenPlantbook"
HEADERS: Final = {"User-Agent": "SoilMate (https://github.com/rumil/soil-mate)"}
TIMEOUT: Final = aiohttp.ClientTimeout(total=20)
MAX_BYTES: Final = 2_000_000
CHUNK: Final = 64 * 1024
PNG_END: Final = b"IEND\xaeB`\x82"  # the last chunk of every PNG, with its CRC
MIMES: Final = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}


class PhotoError(Exception):
    """OpenPlantbook or its image server could not be reached or answered unexpectedly."""


@dataclass(frozen=True, slots=True)
class Photo:
    """A species photo and where it comes from."""

    pid: str  # OpenPlantbook plant id
    url: str  # where the photo was downloaded from
    mime: str
    source: str = SOURCE

    @property
    def extension(self) -> str:
        return MIMES[self.mime]

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Mapping[str, Any]) -> Photo:
        known: dict[str, Any] = {f.name: data[f.name] for f in fields(cls) if f.name in data}
        return cls(**known)


def image_url(detail: Mapping[str, Any] | None) -> str | None:
    """The photo named by an OpenPlantbook plant record (HTTPS only)."""
    url = (detail or {}).get("image_url")
    if not isinstance(url, str) or urlsplit(url).scheme != "https" or not urlsplit(url).netloc:
        return None
    return url


async def find_photo(
    client: OpenPlantbookClient,
    scientific_name: str,
    now: datetime,
    detail: Mapping[str, Any] | None = None,
    synonyms: Sequence[str] = (),
) -> tuple[str, str] | None:
    """The species' OpenPlantbook id and photo URL, or None when it has none.

    ``detail`` is a plant record already cached for the species (species outside the library);
    otherwise the species is searched by its scientific name and then by its synonyms, in order,
    until a record with a photo is found: OpenPlantbook often keeps a plant under an earlier name
    (``sansevieria trifasciata`` for *Dracaena trifasciata*).
    """
    if (url := image_url(detail)) is not None and detail is not None:
        return str(detail.get("pid") or scientific_name), url
    for name in (scientific_name, *synonyms):
        try:
            pid = best_pid(await client.search(name, now), name)
            found = await client.detail(pid, now) if pid else None
        except OpenPlantbookError as err:
            raise PhotoError(str(err)) from err
        if found is not None and (url := image_url(found)) is not None:
            return str(found.get("pid") or name), url
    return None


async def download(session: aiohttp.ClientSession, url: str) -> tuple[bytes, str]:
    """The photo's complete bytes (at most ``MAX_BYTES``) and its type.

    The body is read to its end: ``StreamReader.read(n)`` returns only what has arrived so far,
    which cut every photo of v0.8.0 after its first network chunk (about 14 KB).
    """
    body = bytearray()
    try:
        async with session.get(url, headers=HEADERS, timeout=TIMEOUT) as resp:
            resp.raise_for_status()
            if resp.content_type not in MIMES:
                raise PhotoError(f"not an image: {resp.content_type}")
            mime = resp.content_type
            async for chunk in resp.content.iter_chunked(CHUNK):
                body += chunk
                if len(body) > MAX_BYTES:
                    raise PhotoError("image too large")
    except (aiohttp.ClientError, TimeoutError) as err:
        raise PhotoError(str(err)) from err
    if not complete_image(bytes(body), mime):
        raise PhotoError("image empty or incomplete")
    return bytes(body), mime


def complete_image(body: bytes, mime: str) -> bool:
    """Whether the bytes are a whole image of this type (its start and end markers are there)."""
    match mime:
        case "image/jpeg":
            return body.startswith(b"\xff\xd8") and body.rstrip(b"\x00\r\n ").endswith(b"\xff\xd9")
        case "image/png":
            return body.startswith(b"\x89PNG\r\n\x1a\n") and body.endswith(PNG_END)
        case "image/webp":
            return (
                len(body) >= 12
                and body[:4] == b"RIFF"
                and body[8:12] == b"WEBP"
                and int.from_bytes(body[4:8], "little") + 8 <= len(body)
            )
    return False
