"""Shared cached provider request behavior."""

from typing import Any

from backend.conf.settings import Settings
from backend.contracts import ApiResponse
from backend.exceptions import DataSourceError
from backend.infra.cache.redis import JsonCache
from backend.infra.http.http_client import HttpClient


class ProviderService:
    """Common cached provider request behavior."""

    def __init__(
        self,
        upstream: HttpClient,
        cache: JsonCache,
        settings: Settings,
    ) -> None:
        """Initialize the shared upstream, cache, and configuration dependencies.

        Args:
            upstream: HTTP client used to request provider data.
            cache: Cache used to store successful provider responses.
            settings: Application settings containing provider credentials.

        Returns:
            None.

        Examples:
            >>> provider = ProviderService(upstream, cache, settings)
        """
        self.upstream = upstream
        self.cache = cache
        self.settings = settings

    def data_gov_headers(self) -> dict[str, str]:
        """Build JSON headers for Data.gov.sg requests.

        Adds the configured API key when one is available.

        Returns:
            Request headers, including the optional Data.gov.sg API key.

        Examples:
            >>> headers = provider.data_gov_headers()
        """
        headers = {"Accept": "application/json"}
        if self.settings.data_gov_api_key:
            headers["X-Api-Key"] = self.settings.data_gov_api_key
        return headers

    def lta_headers(self) -> dict[str, str]:
        """Build authenticated JSON headers for LTA DataMall requests.

        Returns:
            Request headers containing the configured LTA account key.

        Raises:
            DataSourceError: If the LTA API key is not configured.

        Examples:
            >>> headers = provider.lta_headers()
        """
        if not self.settings.lta_api_key:
            raise DataSourceError("LTA_API_KEY is not configured", 503)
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
        """Fetch JSON through the shared cache.

        Request parameters are included in the cache key so distinct queries do
        not share a cached response.

        Args:
            namespace: Cache namespace for this provider resource.
            url: Provider endpoint to request.
            params: Optional query parameters sent with the request.
            headers: Optional request headers.
            ttl: Optional freshness duration in seconds.
            stale_ttl: Optional stale-response duration in seconds.

        Returns:
            The cached or newly fetched API response.

        Examples:
            >>> response = await provider.cached_get(
            ...     "weather:realtime:air-temperature",
            ...     "https://api.example.test/weather",
            ...     params={"metric": "air-temperature"},
            ...     ttl=120,
            ... )
        """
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
        """Fetch and cache an official HTML page as text.

        Args:
            namespace: Cache namespace for the page.
            url: Official page URL to request.
            ttl: Freshness duration in seconds.
            stale_ttl: Stale-response duration in seconds.
            headers: Optional request headers that override defaults.

        Returns:
            The cached or newly fetched page response.

        Examples:
            >>> page = await provider.cached_text(
            ...     "healthcare:wait-times:example",
            ...     "https://hospital.example.test/wait-times",
            ...     ttl=1800,
            ... )
        """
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
