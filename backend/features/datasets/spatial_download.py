"""Fetch bounded preview JSON, including vetted Data.gov.sg storage objects."""

import asyncio
import json
from typing import Any
from urllib.parse import urlsplit

import httpx
from backend.features.datasets.preview_data import PreviewUnavailable
from backend.infra.http.http_client import HttpClient

MAX_GEOJSON_BYTES = 2 * 1024 * 1024
_MAX_CSV_BYTES = 2 * 1024 * 1024
_MAX_POLL_BYTES = 16 * 1024
_MAX_PREVIEW_SECONDS = 8.0
_POLL_API = "https://api-open.data.gov.sg/v1/public/api/datasets"
_STORAGE_HOST = "s3.ap-southeast-1.amazonaws.com"
_STORAGE_BUCKET = "blobs.data.gov.sg"
_UNAVAILABLE_MESSAGE = "A preview is unavailable. Open the official dataset."
_TIMEOUT_MESSAGE = "The preview timed out. Open the official dataset."
_SIZE_MESSAGE = "The dataset response is too large to preview."


class _DownloadUrl(httpx.URL):
    """Keep the signing query on the wire but out of HTTPX's request logs."""

    def __str__(self) -> str:
        return super().__str__().partition("?")[0]


async def spatial_payload(
    upstream: HttpClient,
    dataset_id: str,
    *,
    headers: dict[str, str],
    timeout_seconds: float,
) -> Any:
    """Read JSON from the exact dataset-specific object advertised by Data.gov.sg.

    Args:
        upstream: Application HTTP client wrapper.
        dataset_id: Validated ID of the selected GeoJSON dataset.
        headers: Headers for the fixed provider API only.
        timeout_seconds: Application request timeout, capped for previews.

    Returns:
        Decoded GeoJSON payload within the preview allowance.

    Raises:
        PreviewUnavailable: If the download is unsafe, invalid, slow, or too large.

    Examples:
        >>> data = await spatial_payload(
        ...     upstream, "d_99b71f5d34cf57a3a592fbfdef1f42b6",
        ...     headers={"Accept": "application/json"}, timeout_seconds=5,
        ... )
    """
    try:
        async with asyncio.timeout(min(timeout_seconds, _MAX_PREVIEW_SECONDS)):
            poll = await _bounded_json(
                upstream,
                httpx.Request(
                    "GET", f"{_POLL_API}/{dataset_id}/poll-download", headers=headers
                ),
                _MAX_POLL_BYTES,
            )
            target = _storage_target(poll, dataset_id)
            # A bare request avoids merging the client's headers, auth, or cookies.
            request = httpx.Request(
                "GET",
                target,
                headers={"Accept": "application/geo+json, application/json"},
            )
            request.url = target
            return await _bounded_json(upstream, request, MAX_GEOJSON_BYTES)
    except TimeoutError:
        raise PreviewUnavailable(_TIMEOUT_MESSAGE) from None


async def table_payload(
    upstream: HttpClient,
    url: str,
    *,
    params: dict[str, str | int],
    headers: dict[str, str],
    timeout_seconds: float,
) -> Any:
    """Read a datastore sample within both its row and response-byte bounds.

    Args:
        upstream: Application HTTP client wrapper.
        url: Fixed official datastore endpoint.
        params: Selected resource ID and the maximum requested row count.
        headers: Headers for the fixed provider API.
        timeout_seconds: Application request timeout, capped for previews.

    Returns:
        The decoded datastore response.

    Raises:
        PreviewUnavailable: If the response is invalid, slow, or too large.

    Examples:
        >>> data = await table_payload(
        ...     upstream, "https://data.gov.sg/api/action/datastore_search",
        ...     params={"resource_id": dataset_id, "limit": 200},
        ...     headers={}, timeout_seconds=5,
        ... )
    """
    try:
        async with asyncio.timeout(min(timeout_seconds, _MAX_PREVIEW_SECONDS)):
            return await _bounded_json(
                upstream,
                httpx.Request("GET", url, params=params, headers=headers),
                _MAX_CSV_BYTES,
            )
    except TimeoutError:
        raise PreviewUnavailable(_TIMEOUT_MESSAGE) from None


def _storage_target(poll: Any, dataset_id: str) -> _DownloadUrl:
    """Reject alternate authorities, paths, and fragments on storage URLs."""
    data = (
        poll.get("data")
        if isinstance(poll, dict) and poll.get("code") in (0, 1)
        else None
    )
    target = data.get("url") if isinstance(data, dict) else None
    if not isinstance(target, str):
        raise PreviewUnavailable(_UNAVAILABLE_MESSAGE)
    try:
        parsed = urlsplit(target)
        if (
            parsed.scheme == "https"
            and parsed.netloc == _STORAGE_HOST
            and parsed.path == f"/{_STORAGE_BUCKET}/{dataset_id}.geojson"
            and not parsed.fragment
        ):
            return _DownloadUrl(target)
    except (ValueError, httpx.InvalidURL):
        raise PreviewUnavailable(_UNAVAILABLE_MESSAGE) from None
    raise PreviewUnavailable(_UNAVAILABLE_MESSAGE)


async def _bounded_json(
    upstream: HttpClient, request: httpx.Request, maximum: int
) -> Any:
    """Read only identity-encoded bytes so decompressors cannot expand unbounded."""
    request.headers["Accept-Encoding"] = "identity"
    try:
        response = await upstream.client.send(
            request, stream=True, auth=None, follow_redirects=False
        )
        try:
            response.raise_for_status()
            body = await _limited_body(response, maximum)
            return json.loads(body)
        finally:
            await response.aclose()
    except httpx.TimeoutException:
        raise PreviewUnavailable(_TIMEOUT_MESSAGE) from None
    except (httpx.HTTPError, ValueError, RecursionError):
        raise PreviewUnavailable(_UNAVAILABLE_MESSAGE) from None


async def _limited_body(response: httpx.Response, maximum: int) -> bytearray:
    """Check declared and actual body size, refusing compressed payloads."""
    if response.headers.get("Content-Encoding", "identity").lower() != "identity":
        raise PreviewUnavailable("The dataset used unsupported content encoding.")
    declared = response.headers.get("Content-Length")
    if declared is not None and int(declared) > maximum:
        raise PreviewUnavailable(_SIZE_MESSAGE, oversized=True)
    body = bytearray()
    async for chunk in response.aiter_bytes():
        if len(body) + len(chunk) > maximum:
            raise PreviewUnavailable(_SIZE_MESSAGE, oversized=True)
        body.extend(chunk)
    return body
