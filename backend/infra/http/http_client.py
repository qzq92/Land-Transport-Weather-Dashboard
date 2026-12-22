"""HTTP access to external data providers with consistent error handling."""

from typing import Any

import httpx

from backend.exceptions import DataSourceError


class HttpClient:
    """Wrap an HTTPX client for external data-provider requests.

    Centralizes response validation and maps HTTP, timeout, network, and invalid
    JSON failures to the application's ``DataSourceError``.

    Args:
        client: Shared asynchronous HTTPX client, typically owned by the app
            lifespan.

    Examples:
        Create the wrapper around a shared HTTPX client:

        ```python
        async with httpx.AsyncClient() as client:
            provider_http = HttpClient(client)
            payload = await provider_http.get_json(
                "https://api.example.com/items"
            )
        ```
    """

    def __init__(self, client: httpx.AsyncClient) -> None:
        """Initialize the wrapper with a shared HTTPX client.

        Args:
            client: Shared asynchronous HTTPX client used for requests.

        Returns:
            None.

        Examples:
            Wrap a lifespan-owned HTTPX client:

            ```python
            provider_http = HttpClient(client)
            ```
        """
        self.client = client

    async def get_json(
        self,
        url: str,
        *,
        params: dict[str, Any] | None = None,
        headers: dict[str, str] | None = None,
    ) -> Any:
        """GET a resource and decode its JSON response.

        Args:
            url: Absolute URL of the provider resource.
            params: Optional query parameters.
            headers: Optional request headers.

        Returns:
            The decoded JSON value returned by the provider.

        Raises:
            DataSourceError: If the provider request fails or returns invalid
                JSON.

        Examples:
            Fetch JSON using the shared provider wrapper:

            ```python
            payload = await provider_http.get_json(
                "https://api.example.com/items",
                params={"limit": 10},
            )
            ```
        """
        return await self._request_json(
            "GET",
            url,
            params=params,
            headers=headers,
        )

    async def get_text(
        self,
        url: str,
        *,
        headers: dict[str, str] | None = None,
    ) -> str:
        """GET a resource and return its successful response body as text.

        Args:
            url: Absolute URL of the provider resource.
            headers: Optional request headers.

        Returns:
            The response body as text.

        Raises:
            DataSourceError: If the provider request fails.

        Examples:
            Fetch an HTML page from a provider:

            ```python
            page = await provider_http.get_text(
                "https://api.example.com/status"
            )
            ```
        """
        response = await self._request_response("GET", url, headers=headers)
        return response.text

    async def post_json(
        self,
        url: str,
        *,
        payload: dict[str, Any],
        headers: dict[str, str] | None = None,
    ) -> Any:
        """POST a JSON payload and decode the JSON response.

        Args:
            url: Absolute URL of the provider resource.
            payload: JSON object to send in the request body.
            headers: Optional request headers.

        Returns:
            The decoded JSON value returned by the provider.

        Raises:
            DataSourceError: If the provider request fails or returns invalid
                JSON.

        Examples:
            Send a JSON request to a provider:

            ```python
            result = await provider_http.post_json(
                "https://api.example.com/session",
                payload={"name": "example"},
            )
            ```
        """
        return await self._request_json(
            "POST",
            url,
            json=payload,
            headers=headers,
        )

    async def _request_json(
        self,
        method: str,
        url: str,
        **kwargs: Any,
    ) -> Any:
        """Request and decode JSON from a provider.

        Args:
            method: HTTP method to send.
            url: Absolute URL of the provider resource.
            kwargs: Additional keyword arguments forwarded to HTTPX.

        Returns:
            The decoded JSON value returned by the provider.

        Raises:
            DataSourceError: If the request fails or the response is invalid
                JSON.
        """
        response = await self._request_response(method, url, **kwargs)
        try:
            return response.json()
        except ValueError as error:
            raise DataSourceError(
                "Upstream provider returned invalid JSON",
                502,
            ) from error

    async def _request_response(
        self,
        method: str,
        url: str,
        **kwargs: Any,
    ) -> httpx.Response:
        """Send a provider request and normalize HTTPX failures.

        Args:
            method: HTTP method to send.
            url: Absolute URL of the provider resource.
            kwargs: Additional keyword arguments forwarded to HTTPX.

        Returns:
            The successful HTTPX response.

        Raises:
            DataSourceError: If the provider returns an error status, times
                out, or cannot be reached.
        """
        try:
            response = await self.client.request(method, url, **kwargs)
            response.raise_for_status()
            return response
        except httpx.HTTPStatusError as error:
            status = error.response.status_code
            mapped_status = 503 if status in {408, 425, 429} or status >= 500 else 502
            raise DataSourceError(
                f"Upstream provider returned HTTP {status}",
                mapped_status,
            ) from error
        except httpx.TimeoutException as error:
            raise DataSourceError("Upstream provider timed out", 504) from error
        except httpx.RequestError as error:
            raise DataSourceError(
                "Upstream provider is unavailable",
                503,
            ) from error
