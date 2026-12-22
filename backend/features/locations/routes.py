"""Location search and nearby-facility endpoints."""

from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request
from pydantic import StringConstraints

from backend.contracts import ApiResponse
from backend.features.locations.service import LocationService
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
    "/locations/search",
    tags=["locations"],
)
async def search_locations(
    request: Request,
    q: SearchQuery,
    page: Annotated[int, Query(ge=1, le=100)] = 1,
    include_geometry: bool = True,
) -> ApiResponse:
    """Search Singapore addresses with OneMap.

    The page and geometry flag control the requested result page and whether
    geometry is included.

    Args:
        request: FastAPI request used to access the location service.
        q: Address or place text to search for.
        page: One-based page number to retrieve.
        include_geometry: Whether to include result geometry.

    Returns:
        The requested page of location search results.

    Examples:
        GET /locations/search?q=Marina%20Bay&page=1
    """
    service: LocationService = _service(request, "locations")
    return await service.search(q, page, include_geometry)


@router.get(
    "/locations/nearby/{kind}",
    tags=["locations"],
)
async def nearby_locations(
    request: Request,
    kind: Literal["bus-stops", "mrt-stations"],
    latitude: Latitude,
    longitude: Longitude,
    radius_m: Annotated[int, Query(ge=50, le=5000)] = 500,
) -> ApiResponse:
    """Find nearby public-transport facilities through the legacy OneMap API.

    The facility kind selects bus stops or MRT stations around the supplied
    coordinates.

    Args:
        request: FastAPI request used to access the location service.
        kind: Type of public-transport facility to find.
        latitude: Search center latitude.
        longitude: Search center longitude.
        radius_m: Search radius in meters.

    Returns:
        Nearby facilities of the selected kind.

    Examples:
        GET /locations/nearby/bus-stops?latitude=1.3&longitude=103.8
    """
    service: LocationService = _service(request, "locations")
    return await service.nearby(kind, latitude, longitude, radius_m)
