"""Location search and nearby-facility endpoints."""

from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request
from pydantic import StringConstraints

from backend.contracts import ApiResponse
from backend.features._shared import _service
from backend.features.locations.service import LocationService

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
    """Search Singapore addresses with OneMap."""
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
    """Find nearby public-transport facilities through the legacy OneMap API."""
    service: LocationService = _service(request, "locations")
    return await service.nearby(kind, latitude, longitude, radius_m)
