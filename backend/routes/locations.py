"""Location search and nearby-facility endpoints."""

from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request
from pydantic import StringConstraints

from backend.contracts import ApiResponse
from backend.presenters import nearby_places, search_places
from backend.routes._shared import _collect, _service
from backend.services import LocationService, TransitService, TransportService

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


@router.get(
    "/nearby/search",
    tags=["locations"],
)
async def nearby_search(
    request: Request,
    q: SearchQuery,
) -> ApiResponse:
    """Return the frontend location-search view."""
    service: LocationService = _service(request, "locations")
    response = await service.search(q, 1, True)
    return response.model_copy(update={"data": search_places(response.data)})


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
    """Combine LTA, station-directory, and amenity data within the radius."""
    locations: LocationService = _service(request, "locations")
    transit: TransitService = _service(request, "transit")
    transport: TransportService = _service(request, "transport")
    payloads, metadata = await _collect(
        {
            "bus-stops": transit.all_bus_stops,
            "taxi-stands": transport.taxi_stands,
            "carparks": transport.all_carparks,
            "bicycle-parking": lambda: transport.bicycle_parking(
                latitude, longitude, radius
            ),
            "ev-charging": transport.ev_chargers_batch,
            "parks": lambda: locations.amenity("parks"),
            "sports-fields": lambda: locations.amenity("sports-fields"),
            "recycling-bins": lambda: locations.amenity("recycling-bins"),
            "hawker-centres": lambda: locations.amenity("hawker-centres"),
        }
    )
    nearby_arrivals = await transit.nearby_bus_arrivals(
        payloads.get("bus-stops"),
        latitude,
        longitude,
        radius,
    )
    bus_records = payloads.get("bus-stops")
    if isinstance(bus_records, dict):
        for record in bus_records.get("value", []):
            if isinstance(record, dict):
                arrivals = nearby_arrivals.get(str(record.get("BusStopCode")))
                if arrivals is not None:
                    record["arrivals"] = arrivals.get("arrivals", [])
    return ApiResponse(
        data=nearby_places(latitude, longitude, payloads, radius_m=radius),
        meta=metadata,
    )
