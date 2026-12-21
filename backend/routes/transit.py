"""Bus and rail transit endpoints."""

import asyncio
from datetime import UTC, datetime
from typing import Annotated, Any, Literal

from fastapi import APIRouter, HTTPException, Query, Request, status

from backend.bus_views import bus_service_view, bus_stop_locations, buses_view
from backend.contracts import ApiResponse
from backend.exceptions import UpstreamError
from backend.presenters import crowding_view, rail_status_view
from backend.routes._shared import _service
from backend.services import TransitService

BusStopCode = Annotated[str, Query(pattern=r"^\d{5}$")]
ServiceNumber = Annotated[
    str | None,
    Query(pattern=r"^[A-Za-z0-9]{1,4}$"),
]
TrainLine = Literal[
    "BPL",
    "CCL",
    "CEL",
    "CGL",
    "DTL",
    "EWL",
    "NEL",
    "NSL",
    "PLRT",
    "SLRT",
    "TEL",
]

router = APIRouter()


@router.get(
    "/transit/bus/locations",
    tags=["transit"],
)
async def bus_locations(request: Request) -> ApiResponse:
    """Return coordinates for plotting bus stops on the arrivals map."""
    service: TransitService = _service(request, "transit")
    response = await service.bus_stops(0)
    stops = await service.bus_stop_index()
    return response.model_copy(
        update={"data": bus_stop_locations(stops)}
    )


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
    response = await service.bus_routes(0)
    stops_result, records = await asyncio.gather(
        service.bus_stop_index(),
        service.bus_route_records(service_no),
        return_exceptions=True,
    )
    if isinstance(records, BaseException):
        raise records
    stops = {} if isinstance(stops_result, BaseException) else stops_result
    route_stop_codes = sorted(
        {
            str(record.get("BusStopCode"))
            for record in records
            if record.get("BusStopCode")
        }
    )
    arrival_results = await asyncio.gather(
        *(service.bus_arrivals(code, service_no) for code in route_stop_codes),
        return_exceptions=True,
    )
    next_arrivals: dict[str, dict[str, Any]] = {}
    reported_buses: dict[str, list[dict[str, Any]]] = {}
    for code, arrival_result in zip(route_stop_codes, arrival_results, strict=True):
        if isinstance(arrival_result, BaseException):
            continue
        normalized = buses_view(arrival_result.data, code, stops)
        service_arrival = next(
            (
                item
                for item in normalized["arrivals"]
                if item["service_no"].upper() == service_no.upper()
            ),
            None,
        )
        if service_arrival:
            visits = service_arrival["visits"]
            reported_buses[code] = visits
            if visits:
                next_arrivals[code] = visits[0]
    return response.model_copy(
        update={
            "data": bus_service_view(
                records,
                service_no,
                stops,
                next_arrivals,
                reported_buses,
            )
        }
    )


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
    "/transit/rail/banner",
    tags=["transit"],
)
async def rail_banner(request: Request) -> ApiResponse:
    """Return the operational rail status shown on every dashboard tab."""
    service: TransitService = _service(request, "transit")
    response = await service.rail("status", None)
    rail_status = rail_status_view(response.data)
    rail_status["updated_at"] = datetime.now(tz=UTC).isoformat()
    return response.model_copy(update={"data": rail_status})


@router.get(
    "/transit/rail/{resource}",
    tags=["transit"],
)
async def rail_resource(
    request: Request,
    resource: Literal["status", "crowding", "forecast"],
    train_line: TrainLine | None = None,
) -> ApiResponse:
    """Return rail status, current crowding, or crowd forecast data."""
    service: TransitService = _service(request, "transit")
    return await service.rail(resource, train_line)


async def _crowding_response(
    request: Request,
    resource: Literal["crowding", "forecast"],
    train_line: TrainLine | None,
) -> ApiResponse:
    """Normalize platform crowd records and stamp the requested train line."""
    service: TransitService = _service(request, "transit")
    response = await service.rail(resource, train_line)
    crowding = crowding_view(response.data)
    if train_line:
        crowding["readings"] = [
            {**reading, "line": train_line}
            for reading in crowding["readings"]
        ]
    return response.model_copy(update={"data": crowding})


@router.get(
    "/transit/crowding",
    tags=["transit"],
)
async def crowding_summary(
    request: Request,
    train_line: TrainLine | None = None,
) -> ApiResponse:
    """Return normalized realtime rail crowding records."""
    return await _crowding_response(request, "crowding", train_line)


@router.get(
    "/transit/crowding/forecast",
    tags=["transit"],
)
async def crowding_forecast_summary(
    request: Request,
    train_line: TrainLine | None = None,
) -> ApiResponse:
    """Return normalized 24-hour rail crowd forecasts."""
    return await _crowding_response(request, "forecast", train_line)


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
    response = await service.bus_arrivals(stop_code, service_no)
    try:
        stops = await service.bus_stop_index()
    except UpstreamError:
        stops = {}
    return response.model_copy(
        update={"data": buses_view(response.data, stop_code, stops)}
    )
