"""Shared partial-success aggregation for provider calls."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from backend.contracts import ApiResponse, CacheMetadata
from backend.exceptions import DataSourceError


async def gather_named(
    calls: dict[str, Callable[[], Awaitable[ApiResponse]]],
) -> tuple[dict[str, Any], dict[str, str]]:
    """Run named provider calls concurrently and retain partial successes.

    Args:
        calls: Provider names mapped to zero-argument asynchronous callables.

    Returns:
        JSON-ready successful responses and error messages, each keyed by name.

    Examples:
        >>> from datetime import UTC, datetime
        >>> async def fetch_weather():
        ...     metadata = CacheMetadata(
        ...         state="miss",
        ...         key="weather",
        ...         fetched_at=datetime.now(UTC),
        ...         age_seconds=0,
        ...     )
        ...     return ApiResponse(data={"rainfall": 0}, meta=metadata)
        >>> data, errors = asyncio.run(
        ...     gather_named({"weather": fetch_weather})
        ... )
        >>> data["weather"]["data"]
        {'rainfall': 0}
    """
    names = list(calls)
    results = await asyncio.gather(
        *(calls[name]() for name in names),
        return_exceptions=True,
    )
    data: dict[str, Any] = {}
    errors: dict[str, str] = {}
    for name, result in zip(names, results, strict=True):
        if isinstance(result, BaseException):
            errors[name] = str(result)
        else:
            data[name] = result.model_dump(mode="json")
    return data, errors


async def collect_api_responses(
    calls: dict[str, Callable[[], Awaitable[ApiResponse]]],
) -> tuple[dict[str, Any], CacheMetadata]:
    """Collect successful provider payloads and their cache metadata.

    Args:
        calls: Provider names mapped to zero-argument asynchronous callables.

    Returns:
        Available payloads keyed by provider and metadata from the first success.

    Raises:
        DataSourceError: No provider returns an :class:`ApiResponse`.

    Examples:
        >>> from datetime import UTC, datetime
        >>> async def fetch_weather():
        ...     metadata = CacheMetadata(
        ...         state="miss",
        ...         key="weather",
        ...         fetched_at=datetime.now(UTC),
        ...         age_seconds=0,
        ...     )
        ...     return ApiResponse(data={"rainfall": 0}, meta=metadata)
        >>> payloads, metadata = asyncio.run(
        ...     collect_api_responses({"weather": fetch_weather})
        ... )
        >>> payloads["weather"]
        {'rainfall': 0}
    """
    names = list(calls)
    results = await asyncio.gather(
        *(calls[name]() for name in names),
        return_exceptions=True,
    )
    responses = {
        name: result
        for name, result in zip(names, results, strict=True)
        if isinstance(result, ApiResponse)
    }
    if not responses:
        raise DataSourceError(
            "No upstream provider data is currently available",
            503,
        )
    payloads = {name: response.data for name, response in responses.items()}
    return payloads, next(iter(responses.values())).meta
