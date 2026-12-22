"""OneMap location provider operations."""

import asyncio
import time
from typing import Any, Literal

from backend.conf.loader import CONFIG
from backend.conf.settings import Settings
from backend.contracts import ApiResponse
from backend.exceptions import DataSourceError
from backend.features.shared.provider import ProviderService
from backend.infra.cache.redis import JsonCache
from backend.infra.http.http_client import HttpClient

AmenityKind = Literal["parks", "sports-fields", "recycling-bins", "hawker-centres"]
class LocationService(ProviderService):
    """OneMap address search and legacy nearby transport endpoints."""

    def __init__(
        self,
        upstream: HttpClient,
        cache: JsonCache,
        settings: Settings,
    ) -> None:
        """Initialize OneMap access and token-refresh state.

        Args:
            upstream: HTTP client used for OneMap requests.
            cache: Cache used for location and amenity responses.
            settings: Application settings containing OneMap credentials.

        Returns:
            None.

        Examples:
            >>> service = LocationService(upstream, cache, settings)
        """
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
        """Search OneMap addresses, optionally including geometry.

        Args:
            query: Address or place text to search for.
            page: OneMap result page number.
            include_geometry: Whether returned results should include geometry.

        Returns:
            OneMap search results for the requested page.

        Raises:
            DataSourceError: If OneMap credentials are unavailable or token
                acquisition fails.

        Examples:
            >>> results = await service.search("Marina Bay", 1, False)
        """
        token = await self._get_token()
        if not token:
            raise DataSourceError("OneMap authentication is not configured", 503)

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
        """Fetch legacy OneMap results for nearby transit stops or stations.

        Args:
            kind: Nearby transit resource to query.
            latitude: Search center latitude.
            longitude: Search center longitude.
            radius_m: Search radius in meters.

        Returns:
            Nearby bus-stop or MRT/LRT provider results.

        Raises:
            DataSourceError: If OneMap token retrieval fails.

        Examples:
            >>> results = await service.nearby(
            ...     "bus-stops", 1.283, 103.851, 500
            ... )
        """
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
        """Download and cache a public amenity dataset.

        Args:
            kind: Amenity dataset to retrieve.

        Returns:
            The cached or downloaded GeoJSON provider response.

        Raises:
            DataSourceError: If the provider does not supply a secure download
                URL.

        Examples:
            >>> parks = await service.amenity("parks")
        """
        poll_url = {
            "parks": CONFIG['PARKS_POLL_DOWNLOAD_URL'],
            "sports-fields": CONFIG['SPORTS_FIELDS_POLL_DOWNLOAD_URL'],
            "recycling-bins": CONFIG['RECYCLING_BINS_POLL_DOWNLOAD_URL'],
            "hawker-centres": CONFIG['HAWKER_CENTRES_POLL_DOWNLOAD_URL'],
        }[kind]

        async def fetch() -> Any:
            """Resolve and fetch the dataset's secure download URL.

            Returns:
                The downloaded amenity dataset.

            Raises:
                DataSourceError: If the polling response has no HTTPS URL.
            """
            poll = await self.upstream.get_json(
                poll_url,
                headers=self.data_gov_headers(),
            )
            data = poll.get("data", {}) if isinstance(poll, dict) else {}
            download_url = data.get("url") if isinstance(data, dict) else None
            if not isinstance(download_url, str) or not download_url.startswith(
                "https://"
            ):
                raise DataSourceError(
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
        """Return a valid OneMap token, refreshing it when necessary.

        Configured API keys take precedence over email-based token retrieval.
        Concurrent refreshes share a lock to avoid duplicate login requests.

        Returns:
            A configured or newly retrieved access token, or ``None`` when no
            OneMap credentials are configured.

        Raises:
            DataSourceError: If OneMap returns no access token after login.
        """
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
                raise DataSourceError(
                    "OneMap did not return an access token",
                    502,
                )
            self._token = str(token)
            self._token_expires_at = time.time() + 86400
            return self._token
