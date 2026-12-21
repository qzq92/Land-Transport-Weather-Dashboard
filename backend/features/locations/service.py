"""OneMap location provider operations."""

import asyncio
import time
from typing import Any, Literal

from backend.conf.loader import CONFIG
from backend.conf.settings import Settings
from backend.contracts import ApiResponse
from backend.exceptions import UpstreamError
from backend.features.shared.provider import ProviderService
from backend.redis.cache import JsonCache
from backend.upstream import UpstreamClient

AmenityKind = Literal["parks", "sports-fields", "recycling-bins", "hawker-centres"]
class LocationService(ProviderService):
    """OneMap address search and legacy nearby transport endpoints."""

    def __init__(
        self,
        upstream: UpstreamClient,
        cache: JsonCache,
        settings: Settings,
    ) -> None:
        super().__init__(upstream, cache, settings)
        self._token: str | None = None
        self._token_expires_at = 0.0
        self._token_lock = asyncio.Lock()

    async def search(
        self,
        query: str,
        page: int,
        include_geometry: bool,
    ) -> ApiResponse:
        """Search OneMap for Singapore addresses and optional geometry."""
        token = await self._get_token()
        if not token:
            raise UpstreamError("OneMap authentication is not configured", 503)

        params = {
            "searchVal": query,
            "returnGeom": "Y" if include_geometry else "N",
            "getAddrDetails": "Y",
            "pageNum": page,
        }
        return await self.cached_get(
            "locations:search",
            CONFIG['ONEMAP_SEARCH_URL'],
            params=params,
            headers={"Authorization": token},
            ttl=86400,
        )

    async def nearby(
        self,
        kind: Literal["bus-stops", "mrt-stations"],
        latitude: float,
        longitude: float,
        radius_m: int,
    ) -> ApiResponse:
        """Return legacy OneMap nearby bus-stop or MRT/LRT results."""
        urls = {
            "bus-stops": CONFIG['ONEMAP_NEAREST_BUS_STOPS_URL'],
            "mrt-stations": CONFIG['ONEMAP_NEAREST_MRT_STOPS_URL'],
        }
        token = await self._get_token()
        return await self.cached_get(
            f"locations:nearby:{kind}",
            urls[kind],
            params={
                "latitude": latitude,
                "longitude": longitude,
                "radius_in_meters": radius_m,
            },
            headers={"Authorization": token} if token else None,
            ttl=600,
        )

    async def amenity(self, kind: AmenityKind) -> ApiResponse:
        """Download and cache a public amenity GeoJSON dataset."""
        poll_url = {
            "parks": CONFIG['PARKS_POLL_DOWNLOAD_URL'],
            "sports-fields": CONFIG['SPORTS_FIELDS_POLL_DOWNLOAD_URL'],
            "recycling-bins": CONFIG['RECYCLING_BINS_POLL_DOWNLOAD_URL'],
            "hawker-centres": CONFIG['HAWKER_CENTRES_POLL_DOWNLOAD_URL'],
        }[kind]

        async def fetch() -> Any:
            poll = await self.upstream.get_json(
                poll_url,
                headers=self.data_gov_headers(),
            )
            data = poll.get("data", {}) if isinstance(poll, dict) else {}
            download_url = data.get("url") if isinstance(data, dict) else None
            if not isinstance(download_url, str) or not download_url.startswith(
                "https://"
            ):
                raise UpstreamError(
                    "Amenity provider did not return a secure download URL",
                    502,
                )
            return await self.upstream.get_json(download_url)

        return await self.cache.get_or_fetch(
            f"locations:amenity:{kind}",
            {"poll_url": poll_url},
            fetch,
            ttl_seconds=86400,
            stale_seconds=604800,
        )

    async def _get_token(self) -> str | None:
        if self.settings.onemap_api_key:
            return self.settings.onemap_api_key
        if not (
            self.settings.onemap_email
            and self.settings.onemap_email_password
        ):
            return None
        if self._token and time.time() < self._token_expires_at:
            return self._token
        async with self._token_lock:
            if self._token and time.time() < self._token_expires_at:
                return self._token
            payload = {
                "email": self.settings.onemap_email,
                "password": self.settings.onemap_email_password,
            }
            result = await self.upstream.post_json(
                CONFIG['ONEMAP_TOKEN_URL'],
                payload=payload,
            )
            token = result.get("access_token") if isinstance(result, dict) else None
            if not token:
                raise UpstreamError("OneMap did not return an access token", 502)
            self._token = str(token)
            self._token_expires_at = time.time() + 86400
            return self._token
