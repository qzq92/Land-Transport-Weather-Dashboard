"""Bus routes, stop, and arrival endpoints."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, status

from backend.contracts import ApiResponse
from backend.features._shared import _service
from backend.features.transit.service import TransitService

BusStopCode = Annotated[str, Query(pattern=r"^\d{5}$")]
ServiceNumber = Annotated[
    str | None,
    Query(pattern=r"^[A-Za-z0-9]{1,4}$"),
]

router = APIRouter()


@router.get(
    "/transit/bus/locations",
    tags=["transit"],
)
async def bus_locations(request: Request) -> ApiResponse:
    """Return coordinates for plotting bus stops on the arrivals map."""
    service: TransitService = _service(request, "transit")
    return await service.bus_locations_view()


@router.get(
    "/transit/bus/routes",
    tags=["transit"],
)
async def bus_route(
    request: Request,
    service_no: Annotated[str, Query(pattern=r"^[A-Za-z0-9]{1,4}")],
) -> ApiResponse:
    """Return ordered stops for one bus service."""
    service: TransitService = _service(request, "transit")
    return await service.bus_route_view(service_no)


@router.get(
    "/transit/bus/stops",
    tags=["transit"],
)
async def bus_stops(
    request: Request,
    skip: Annotated[int, Query(ge=0, le=100000, multiple_of=500)] = 0,
) -> ApiResponse:
    """Return one LTA bus-stop page."""
    service: TransitService = _service(request, "transit")
    return await service.bus_stops(skip)


@router.get(
    "/transit/bus/arrivals",
    tags=["transit"],
)
async def bus_arrivals(
    request: Request,
    bus_stop_code: BusStopCode,
    service_no: ServiceNumber = None,
) -> ApiResponse:
    """Return arrivals at one bus stop, optionally for one service."""
    service: TransitService = _service(request, "transit")
    return await service.bus_arrivals(bus_stop_code, service_no)


@router.get(
    "/transit/bus/services",
    tags=["transit"],
)
async def bus_services(
    request: Request,
    skip: Annotated[int, Query(ge=0, le=100000, multiple_of=500)] = 0,
) -> ApiResponse:
    """Return one LTA bus-service page."""
    service: TransitService = _service(request, "transit")
    return await service.bus_services(skip)


@router.get(
    "/transit/buses",
    tags=["transit"],
)
async def buses_summary(
    request: Request,
    stop_code: BusStopCode | None = None,
    service_no: ServiceNumber = None,
) -> ApiResponse:
    """Return normalized arrivals for the React bus search."""
    if stop_code is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="A bus stop code is required for live arrivals",
        )
    service: TransitService = _service(request, "transit")
    return await service.bus_arrivals_view(stop_code, service_no)
