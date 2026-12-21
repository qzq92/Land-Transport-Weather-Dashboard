"""Helpers shared by the API route modules."""

import asyncio

from fastapi import HTTPException, Request, status

from backend.contracts import ApiResponse, CacheMetadata


def _service(request: Request, name: str):
    try:
        return getattr(request.app.state.services, name)
    except AttributeError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Application services are not initialized",
        ) from error


async def _collect(
    calls,
) -> tuple[dict[str, object], CacheMetadata]:
    """Collect partial provider responses and retain cache metadata."""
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
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="No upstream provider data is currently available",
        )
    payloads = {name: response.data for name, response in responses.items()}
    metadata = next(iter(responses.values())).meta
    return payloads, metadata
