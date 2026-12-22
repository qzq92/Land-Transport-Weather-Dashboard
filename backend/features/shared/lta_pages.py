"""LTA DataMall paging and batch-download helpers."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from backend.contracts import ApiResponse, LtaODataPayload

CachedGet = Callable[..., Awaitable[ApiResponse]]


def secure_batch_link(payload: Any) -> str | None:
    """Find an HTTPS download link in an LTA batch listing payload.

    Args:
        payload: Provider response or nested batch-listing data.

    Returns:
        The first recognized HTTPS link, or ``None`` if none is present.

    Examples:
        >>> secure_batch_link({"Link": "https://example.com/data.csv"})
        'https://example.com/data.csv'
    """
    if not isinstance(payload, dict):
        return None
    for key in ("Link", "link", "url"):
        value = payload.get(key)
        if isinstance(value, str) and value.startswith("https://"):
            return value
    items = payload.get("value")
    if isinstance(items, list) and len(items) == 1 and isinstance(items[0], dict):
        link = items[0].get("Link") or items[0].get("url")
        if isinstance(link, str) and link.startswith("https://"):
            return link
    nested = payload.get("data")
    return secure_batch_link(nested) if isinstance(nested, dict) else None


def _page_records(payload: LtaODataPayload | dict[str, Any]) -> list[dict[str, Any]]:
    """Extract dictionary records from an OData page's ``value`` list.

    Args:
        payload: A decoded OData page.

    Returns:
        Dictionary entries from ``value``, or an empty list for other shapes.
    """
    if not isinstance(payload, dict):
        return []
    page = payload.get("value", [])
    if not isinstance(page, list):
        return []
    return [item for item in page if isinstance(item, dict)]


async def paged_lta_values(
    cached_get: CachedGet,
    headers: dict[str, str],
    namespace: str,
    url: str,
    *,
    ttl: int,
    max_skip: int,
    page_size: int = 50,
    extra_params: dict[str, Any] | None = None,
) -> ApiResponse:
    """Fetch LTA OData pages concurrently and combine their records.

    The first page determines the page stride; later batches contain up to eight
    requests and stop when a page is empty or shorter than ``page_size``.

    Args:
        cached_get: Asynchronous cached HTTP getter.
        headers: Request headers passed to each provider request.
        namespace: Cache namespace for these requests.
        url: LTA endpoint URL.
        ttl: Cache lifetime passed to ``cached_get``.
        max_skip: Exclusive upper bound for OData ``$skip`` values.
        page_size: Expected number of records in a full page.
        extra_params: Additional query parameters shared by every page.

    Returns:
        The first or last fetched response with all records in its ``value``.

    Raises:
        Exception: An exception raised by ``cached_get`` for a requested page.

    Examples:
        >>> from datetime import UTC, datetime
        >>> async def cached_get(namespace, url, *, params, headers, ttl):
        ...     metadata = CacheMetadata(
        ...         state="miss",
        ...         key=namespace,
        ...         fetched_at=datetime.now(UTC),
        ...         age_seconds=0,
        ...     )
        ...     return ApiResponse(data={"value": []}, meta=metadata)
        >>> response = asyncio.run(paged_lta_values(
        ...     cached_get, {}, "bus-stops", "https://api.example/bus-stops",
        ...     ttl=300, max_skip=5000,
        ... ))
        >>> response.data["value"]
        []
    """

    async def fetch(skip: int) -> ApiResponse:
        """Fetch one page at the specified OData offset.

        Args:
            skip: Offset supplied as the OData ``$skip`` parameter.

        Returns:
            The cached response for that page.
        """
        params = {**(extra_params or {}), "$skip": skip}
        return await cached_get(
            namespace,
            url,
            params=params,
            headers=headers,
            ttl=ttl,
        )

    first = await fetch(0)
    records = _page_records(first.data)
    if not records:
        return first.model_copy(update={"data": {"value": []}})
    observed = len(records)
    if observed < page_size:
        return first.model_copy(update={"data": {"value": records}})

    last = first
    skip = observed
    while skip < max_skip:
        batch = [
            skip + observed * index
            for index in range(8)
            if skip + observed * index < max_skip
        ]
        pages = await asyncio.gather(*(fetch(item) for item in batch))
        finished = False
        for response in pages:
            last = response
            page = _page_records(response.data)
            if not page:
                finished = True
                break
            records.extend(page)
            if len(page) < page_size:
                finished = True
                break
        if finished:
            break
        skip = batch[-1] + observed
    return last.model_copy(update={"data": {"value": records}})
