"""Nearby search and facility endpoints for the Nearby UI."""

from typing import Annotated

from fastapi import APIRouter, Query, Request
from pydantic import StringConstraints

from backend.contracts import ApiResponse
from backend.features._shared import _service
from backend.features.nearby.service import NearbyService

Latitude = Annotated[float, Query(ge=-90, le=90)]
Longitude = Annotated[float, Query(ge=-180, le=180)]
SearchQuery = Annotated[
    str,
    StringConstraints(strip_whitespace=True, min_length=2, max_length=200),
    Query(),
]

router = APIRouter()


@router.get(
    "/nearby/search",
    tags=["locations"],
)
async def nearby_search(
    request: Request,
    q: SearchQuery,
) -> ApiResponse:
    """Return address search results for the Nearby UI."""
    service: NearbyService = _service(request, "nearby")
    return await service.search(q)


@router.get(
    "/nearby",
    tags=["locations"],
)
async def nearby_view(
    request: Request,
    latitude: Latitude,
    longitude: Longitude,
    radius: Annotated[int, Query(ge=50, le=5000)] = 2000,
) -> ApiResponse:
    """Combine location, transit, and transport data within the radius."""
    service: NearbyService = _service(request, "nearby")
    return await service.nearby(latitude, longitude, radius)
