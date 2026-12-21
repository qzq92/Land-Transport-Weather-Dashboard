"""Shared cached provider request behavior."""

from typing import Any

from backend.conf.settings import Settings
from backend.contracts import ApiResponse
from backend.exceptions import UpstreamError
from backend.redis.cache import JsonCache
from backend.upstream import UpstreamClient


class ProviderService:
    """Common cached provider request behavior."""

    def __init__(
        self,
        upstream: UpstreamClient,
        cache: JsonCache,
        settings: Settings,
    ) -> None:
        self.upstream = upstream
        self.cache = cache
        self.settings = settings

    def data_gov_headers(self) -> dict[str, str]:
        """Build headers for Data.gov.sg requests, including an optional API key."""
        headers = {"Accept": "application/json"}
        if self.settings.data_gov_api_key:
            headers["X-Api-Key"] = self.settings.data_gov_api_key
        return headers

    def lta_headers(self) -> dict[str, str]:
        """Build authenticated headers for LTA DataMall requests."""
        if not self.settings.lta_api_key:
            raise UpstreamError("LTA_API_KEY is not configured", 503)
        return {
            "Accept": "application/json",
            "AccountKey": self.settings.lta_api_key,
        }

    async def cached_get(
        self,
        namespace: str,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
        ttl: int | None = None,
        stale_ttl: int | None = None,
    ) -> ApiResponse:
        """Fetch JSON through the shared cache with request parameters in its key."""
        key_parameters = {"url": url, **(params or {})}
        return await self.cache.get_or_fetch(
            namespace,
            key_parameters,
            lambda: self.upstream.get_json(
                url,
                params=params,
                headers=headers,
            ),
            ttl_seconds=ttl,
            stale_seconds=stale_ttl,
        )

    async def cached_text(
        self,
        namespace: str,
        url: str,
        *,
        ttl: int,
        stale_ttl: int = 86_400,
        headers: dict[str, str] | None = None,
    ) -> ApiResponse:
        """Fetch and cache an official HTML page as text."""
        request_headers = {"Accept": "text/html", **(headers or {})}
        return await self.cache.get_or_fetch(
            namespace,
            {"url": url},
            lambda: self.upstream.get_text(
                url,
                headers=request_headers,
            ),
            ttl_seconds=ttl,
            stale_seconds=stale_ttl,
        )
