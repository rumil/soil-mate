"""OpenPlantbook adapter (https://open.plantbook.io). Optional; credentials come from the user.

Only temperature ranges are used (decision D-024): humidity, EC and moisture ranges in
OpenPlantbook are generic defaults for almost every species.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Final
from urllib.parse import quote

import aiohttp

from ..core.profile import Layer, Origin

API: Final = "https://open.plantbook.io/api/v1"
TIMEOUT: Final = aiohttp.ClientTimeout(total=20)
TOKEN_MARGIN: Final = timedelta(minutes=5)


class OpenPlantbookError(Exception):
    """Service unreachable or unexpected answer."""


class OpenPlantbookAuthError(OpenPlantbookError):
    """Credentials rejected."""


@dataclass(frozen=True, slots=True)
class SearchHit:
    pid: str
    display_pid: str


class OpenPlantbookClient:
    """Small client with OAuth2 client-credentials token caching."""

    def __init__(self, session: aiohttp.ClientSession, client_id: str, client_secret: str) -> None:
        self._session = session
        self._client_id = client_id
        self._client_secret = client_secret
        self._token: str | None = None
        self._expires: datetime | None = None

    async def _ensure_token(self, now: datetime) -> str:
        if self._token and self._expires and now < self._expires - TOKEN_MARGIN:
            return self._token
        form = {
            "grant_type": "client_credentials",
            "client_id": self._client_id,
            "client_secret": self._client_secret,
        }
        try:
            async with self._session.post(f"{API}/token/", data=form, timeout=TIMEOUT) as resp:
                if resp.status in (400, 401, 403):
                    raise OpenPlantbookAuthError(f"token request rejected ({resp.status})")
                resp.raise_for_status()
                data = await resp.json()
        except (aiohttp.ClientError, TimeoutError) as err:
            raise OpenPlantbookError(str(err)) from err
        self._token = str(data["access_token"])
        self._expires = now + timedelta(seconds=int(data.get("expires_in", 3600)))
        return self._token

    async def _get(self, path: str, params: Mapping[str, Any], now: datetime) -> Any:
        token = await self._ensure_token(now)
        try:
            async with self._session.get(
                f"{API}{path}",
                params=dict(params),
                headers={"Authorization": f"Bearer {token}"},
                timeout=TIMEOUT,
            ) as resp:
                if resp.status in (401, 403):
                    self._token = None
                    raise OpenPlantbookAuthError(f"request rejected ({resp.status})")
                if resp.status == 404:
                    return None
                resp.raise_for_status()
                return await resp.json()
        except (aiohttp.ClientError, TimeoutError) as err:
            raise OpenPlantbookError(str(err)) from err

    async def validate(self, now: datetime) -> None:
        """Raise ``OpenPlantbookAuthError`` if the credentials do not work."""
        self._token = None
        await self._ensure_token(now)

    async def search(self, alias: str, now: datetime) -> list[SearchHit]:
        data = await self._get("/plant/search", {"alias": alias, "limit": 20}, now) or {}
        return [
            SearchHit(str(r["pid"]), str(r.get("display_pid", r["pid"])))
            for r in data.get("results", [])
        ]

    async def detail(self, pid: str, now: datetime) -> dict[str, Any] | None:
        data = await self._get(f"/plant/detail/{quote(pid)}/", {}, now)
        return dict(data) if data else None


def best_pid(hits: list[SearchHit], scientific_name: str) -> str | None:
    """Prefer the species-level record over cultivars."""
    wanted = scientific_name.casefold()
    for hit in hits:
        if hit.pid.casefold() == wanted:
            return hit.pid
    return hits[0].pid if hits else None


def to_layer(detail: Mapping[str, Any]) -> Layer:
    """Map an OpenPlantbook detail record to profile values (temperatures only)."""
    values: dict[str, Any] = {}
    for ours, theirs in (("temperature_min", "min_temp"), ("temperature_max", "max_temp")):
        raw = detail.get(theirs)
        if isinstance(raw, (int, float)) and not isinstance(raw, bool):
            values[ours] = raw
    return Layer(
        Origin.OPENPLANTBOOK,
        values,
        notes={k: f"OpenPlantbook {detail.get('pid', '')}" for k in values},
    )
