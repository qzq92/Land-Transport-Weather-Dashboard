"""Shared partial-success aggregation for provider calls."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from backend.contracts import ApiResponse, CacheMetadata
from backend.exceptions import UpstreamError


async def gather_named(
    calls: dict[str, Callable[[], Awaitable[ApiResponse]]],
) -> tuple[dict[str, Any], dict[str, str]]:
    """Run aggregate calls concurrently while retaining partial successes."""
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
    """Collect available payloads and retain partial-failure semantics."""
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
        raise UpstreamError(
            "No upstream provider data is currently available",
            503,
        )
    payloads = {name: response.data for name, response in responses.items()}
    return payloads, next(iter(responses.values())).meta
