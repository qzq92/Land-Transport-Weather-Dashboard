"""Nearby search and facility endpoints for the Nearby UI."""

from typing import Annotated

from fastapi import APIRouter, Query, Request
from pydantic import StringConstraints

from backend.contracts import ApiResponse
from backend.features.nearby.service import NearbyService
from backend.features.shared.dependencies import _service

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
    """Return address search results for the Nearby UI.

    The query is passed to the nearby service for location lookup.

    Args:
        request: FastAPI request used to access the nearby service.
        q: Address or place text to search for.

    Returns:
        Address search results.

    Examples:
        GET /nearby/search?q=Marina%20Bay
    """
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
    """Combine location, transit, and transport data within the radius.

    The coordinates and radius define the area used to assemble nearby data.

    Args:
        request: FastAPI request used to access the nearby service.
        latitude: Search center latitude.
        longitude: Search center longitude.
        radius: Search radius in meters.

    Returns:
        Nearby location, transit, and transport data.

    Examples:
        GET /nearby?latitude=1.3&longitude=103.8&radius=2000
    """
    service: NearbyService = _service(request, "nearby")
    return await service.nearby(latitude, longitude, radius)
