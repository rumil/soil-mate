"""Species photos from Wikidata (P846 GBIF taxon ID -> P18 image) and Wikimedia Commons (D-076).

Only the GBIF key and the Commons file name are sent. Only free licences are used: CC0, public
domain, CC BY and CC BY-SA (no NC or ND). The thumbnail is downloaded once and cached by the
integration; author and licence come from the file's Commons metadata.
"""

from __future__ import annotations

import html
import re
from dataclasses import asdict, dataclass, fields
from typing import Any, Final

import aiohttp

WIKIDATA: Final = "https://www.wikidata.org/w/api.php"
COMMONS: Final = "https://commons.wikimedia.org/w/api.php"
# Wikimedia asks automated clients for a descriptive User-Agent; the public project page only.
HEADERS: Final = {"User-Agent": "SoilMate (https://github.com/rumil/soil-mate)"}
TIMEOUT: Final = aiohttp.ClientTimeout(total=20)
THUMB_WIDTH: Final = 500  # px; a standard Commons size (about 150 KB), sharp on a card tile
MAX_BYTES: Final = 2_000_000
CHUNK: Final = 64 * 1024
PNG_END: Final = b"IEND\xaeB`\x82"  # the last chunk of every PNG, with its CRC
MIMES: Final = {"image/jpeg": "jpg", "image/png": "png", "image/webp": "webp"}
MAX_FILES: Final = 3  # images tried per species (an item may list several)


class PhotoError(Exception):
    """Wikidata or Commons could not be reached or answered unexpectedly."""


@dataclass(frozen=True, slots=True)
class Photo:
    """A free-licensed species photo and what its licence asks to show."""

    file: str  # Commons file name, without "File:"
    url: str  # thumbnail
    mime: str
    license: str  # short name, e.g. "CC BY-SA 4.0"
    source_url: str  # the file's page on Commons
    author: str | None = None
    license_url: str | None = None

    @property
    def extension(self) -> str:
        return MIMES[self.mime]

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Photo:
        known: dict[str, Any] = {f.name: data[f.name] for f in fields(cls) if f.name in data}
        return cls(**known)


def free_licence(code: str | None) -> bool:
    """Commons licence code (``License`` metadata) allowed for Soil Mate's photos."""
    if not code:
        return False
    code = code.strip().lower()
    if code.startswith(("cc0", "cc-zero", "pd")):
        return True
    if code.startswith("cc-by"):
        return not any(part in code for part in ("-nc", "-nd"))
    return False


def plain_text(value: str | None) -> str | None:
    """Commons metadata is HTML: tags removed, entities decoded, whitespace collapsed."""
    if not value:
        return None
    text = " ".join(html.unescape(re.sub(r"<[^>]+>", " ", value)).split())
    return text or None


async def _get(session: aiohttp.ClientSession, url: str, params: dict[str, str]) -> Any:
    try:
        async with session.get(url, params=params, headers=HEADERS, timeout=TIMEOUT) as resp:
            resp.raise_for_status()
            data = await resp.json()
    except (aiohttp.ClientError, TimeoutError, ValueError) as err:
        raise PhotoError(str(err)) from err
    if not isinstance(data, dict) or "error" in data:
        raise PhotoError(f"unexpected answer from {url}")
    return data


async def _item(session: aiohttp.ClientSession, gbif_key: int) -> str | None:
    """The Wikidata item with this GBIF taxon ID; None when there is none or several."""
    data = await _get(
        session,
        WIKIDATA,
        {
            "action": "query",
            "list": "search",
            "srsearch": f"haswbstatement:P846={gbif_key}",
            "srlimit": "5",
            "srprop": "",
            "format": "json",
            "formatversion": "2",
        },
    )
    hits = [str(hit["title"]) for hit in data.get("query", {}).get("search", [])]
    return hits[0] if len(hits) == 1 else None


async def _files(session: aiohttp.ClientSession, item: str) -> list[str]:
    """The item's images (P18), preferred ones first, deprecated ones left out."""
    data = await _get(
        session,
        WIKIDATA,
        {
            "action": "wbgetclaims",
            "entity": item,
            "property": "P18",
            "format": "json",
            "formatversion": "2",
        },
    )
    claims = data.get("claims", {}).get("P18", [])
    ranked = sorted(
        (c for c in claims if c.get("rank") != "deprecated"),
        key=lambda c: c.get("rank") != "preferred",
    )
    files = [c.get("mainsnak", {}).get("datavalue", {}).get("value") for c in ranked]
    return [f for f in files if isinstance(f, str) and f]


async def _photo(session: aiohttp.ClientSession, file: str) -> Photo | None:
    data = await _get(
        session,
        COMMONS,
        {
            "action": "query",
            "titles": f"File:{file}",
            "prop": "imageinfo",
            "iiprop": "url|extmetadata|mime",
            "iiurlwidth": str(THUMB_WIDTH),
            "iiextmetadatafilter": "LicenseShortName|License|LicenseUrl|Artist",
            "format": "json",
            "formatversion": "2",
        },
    )
    pages = data.get("query", {}).get("pages", [])
    info = (pages[0].get("imageinfo") or [{}])[0] if pages else {}
    meta = {k: v.get("value") for k, v in (info.get("extmetadata") or {}).items()}
    mime, thumb = info.get("mime"), info.get("thumburl")
    if not free_licence(meta.get("License")) or mime not in MIMES or not thumb:
        return None
    return Photo(
        file=file,
        url=str(thumb),
        mime=str(mime),
        license=str(meta.get("LicenseShortName") or meta.get("License")),
        source_url=str(info.get("descriptionurl") or ""),
        author=plain_text(meta.get("Artist")),
        license_url=meta.get("LicenseUrl") or None,
    )


async def find_photo(session: aiohttp.ClientSession, gbif_key: int) -> Photo | None:
    """The species' free-licensed photo, or None when Wikidata has none."""
    item = await _item(session, gbif_key)
    if item is None:
        return None
    for file in (await _files(session, item))[:MAX_FILES]:
        if (photo := await _photo(session, file)) is not None:
            return photo
    return None


async def download(session: aiohttp.ClientSession, photo: Photo) -> bytes:
    """The thumbnail's complete bytes (at most ``MAX_BYTES``).

    The body is read to its end: ``StreamReader.read(n)`` returns only what has arrived so far,
    which cut every photo of v0.8.0 after its first network chunk (about 14 KB).
    """
    body = bytearray()
    try:
        async with session.get(photo.url, headers=HEADERS, timeout=TIMEOUT) as resp:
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
    return bytes(body)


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
