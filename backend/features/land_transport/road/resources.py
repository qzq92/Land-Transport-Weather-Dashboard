"""Transport endpoints used by individual resource views."""

from typing import Annotated, Literal

from fastapi import APIRouter, HTTPException, Query, Request

from backend.contracts import ApiResponse
from backend.features.shared.dependencies import _service

from .service import TransportService

PostalCode = Annotated[str, Query(pattern=r"^\d{6}$")]
SINGAPORE_SOUTH = 1.15
SINGAPORE_WEST = 103.58
SINGAPORE_NORTH = 1.48
SINGAPORE_EAST = 104.15
TRAFFIC_SPEED_BANDS_MIN_ZOOM = 15
TRAFFIC_SPEED_BANDS_MAX_LATITUDE_SPAN = 0.1
TRAFFIC_SPEED_BANDS_MAX_LONGITUDE_SPAN = 0.15

router = APIRouter()


@router.get("/ev/chargers")
async def ev_chargers(
    request: Request,
    postal_code: PostalCode,
) -> ApiResponse:
    """Return EV chargers for a Singapore postal code.

    The route accepts a six-digit postal code and delegates the lookup to the
    transport service.

    Args:
        request: FastAPI request used to access the transport service.
        postal_code: Six-digit Singapore postal code for the lookup.

    Returns:
        EV charger data for the requested postal code.

    Examples:
        GET /land-transport/road/ev/chargers?postal_code=018956
    """
    service: TransportService = _service(request, "transport")
    return await service.ev_chargers(postal_code)


@router.get("/speed-bands")
async def traffic_speed_bands(
    request: Request,
    south: Annotated[float, Query(ge=SINGAPORE_SOUTH, le=SINGAPORE_NORTH)],
    west: Annotated[float, Query(ge=SINGAPORE_WEST, le=SINGAPORE_EAST)],
    north: Annotated[float, Query(ge=SINGAPORE_SOUTH, le=SINGAPORE_NORTH)],
    east: Annotated[float, Query(ge=SINGAPORE_WEST, le=SINGAPORE_EAST)],
    zoom: Annotated[int, Query(ge=TRAFFIC_SPEED_BANDS_MIN_ZOOM, le=18)],
) -> ApiResponse:
    """Return speed-band segments inside a bounded, zoomed map viewport.

    The zoom and coordinate limits protect the endpoint from broad,
    island-wide geometry responses.

    Args:
        request: FastAPI request used to access the transport service.
        south: Southern latitude edge of the visible map.
        west: Western longitude edge of the visible map.
        north: Northern latitude edge of the visible map.
        east: Eastern longitude edge of the visible map.
        zoom: Leaflet zoom level; traffic bands are available from level 15.

    Returns:
        Validated traffic speed-band segments and cache metadata.

    Raises:
        HTTPException: If the viewport edges are reversed or too broad.

    Examples:
        GET /land-transport/road/speed-bands?south=1.30&west=103.80&north=1.34&east=103.85&zoom=15
    """
    if (
        south >= north
        or west >= east
        or north - south > TRAFFIC_SPEED_BANDS_MAX_LATITUDE_SPAN
        or east - west > TRAFFIC_SPEED_BANDS_MAX_LONGITUDE_SPAN
    ):
        raise HTTPException(
            status_code=422,
            detail="Traffic speed-band viewport bounds are invalid or too broad",
        )
    service: TransportService = _service(request, "transport")
    return await service.traffic_speed_bands(
        south=south,
        west=west,
        north=north,
        east=east,
    )


@router.get("/{resource}")
async def transport_resource(
    request: Request,
    resource: Literal[
        "cameras",
        "incidents",
        "travel-times",
        "taxis",
        "carparks",
        "vms",
        "faulty-lights",
    ],
) -> ApiResponse:
    """Return a selected road-transport resource.

    The resource can be cameras, incidents, travel times, taxis, car parks,
    variable-message signs, or faulty lights.

    Args:
        request: FastAPI request used to access the transport service.
        resource: Road-transport resource to retrieve.

    Returns:
        Data for the selected road-transport resource.

    Examples:
        GET /land-transport/road/cameras
    """
    service: TransportService = _service(request, "transport")
    return await service.presented_resource(resource)
