"""Bus routes, stop, and arrival endpoints."""

from typing import Annotated

from fastapi import APIRouter, HTTPException, Query, Request, status

from backend.contracts import ApiResponse
from backend.features.shared.dependencies import _service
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
    """Return bus-stop coordinates for the arrivals map.

    Args:
        request: FastAPI request used to access the transit service.

    Returns:
        Bus-stop location data.

    Examples:
        GET /transit/bus/locations
    """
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
    """Return the ordered stops for one bus service.

    Args:
        request: FastAPI request used to access the transit service.
        service_no: Bus service number whose route to retrieve.

    Returns:
        The selected bus service's route stops.

    Examples:
        GET /transit/bus/routes?service_no=10
    """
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
    """Return one page of LTA bus stops.

    Args:
        request: FastAPI request used to access the transit service.
        skip: Number of bus-stop records to skip before the page.

    Returns:
        The requested page of bus stops.

    Examples:
        GET /transit/bus/stops?skip=0
    """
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
    """Return arrivals at a bus stop, optionally filtered by service.

    Args:
        request: FastAPI request used to access the transit service.
        bus_stop_code: Five-digit code identifying the bus stop.
        service_no: Optional bus service number to filter the arrivals.

    Returns:
        Arrival data for the bus stop and optional service.

    Examples:
        GET /transit/bus/arrivals?bus_stop_code=83139
    """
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
    """Return one page of LTA bus services.

    Args:
        request: FastAPI request used to access the transit service.
        skip: Number of bus-service records to skip before the page.

    Returns:
        The requested page of bus services.

    Examples:
        GET /transit/bus/services?skip=0
    """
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
    """Return normalized arrivals for the React bus search.

    A stop code is required for live arrivals; the service number is optional.

    Args:
        request: FastAPI request used to access the transit service.
        stop_code: Bus stop code for which to retrieve arrivals.
        service_no: Optional bus service number to filter the arrivals.

    Returns:
        Normalized arrival data for the requested bus stop.

    Raises:
        HTTPException: If stop_code is omitted.

    Examples:
        GET /transit/buses?stop_code=83139
    """
    if stop_code is None:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
            detail="A bus stop code is required for live arrivals",
        )
    service: TransitService = _service(request, "transit")
    return await service.bus_arrivals_view(stop_code, service_no)
