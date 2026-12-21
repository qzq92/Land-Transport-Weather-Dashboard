"""Rail service status and crowding endpoints."""

from typing import Literal

from fastapi import APIRouter, Request

from backend.contracts import ApiResponse
from backend.features._shared import _service
from backend.features.transit.service import TransitService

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
    "/transit/rail/banner",
    tags=["transit"],
)
async def rail_banner(request: Request) -> ApiResponse:
    """Return the operational rail status shown on every dashboard tab."""
    service: TransitService = _service(request, "transit")
    return await service.rail_banner()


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


@router.get(
    "/transit/crowding",
    tags=["transit"],
)
async def crowding_summary(
    request: Request,
    train_line: TrainLine | None = None,
) -> ApiResponse:
    """Return normalized realtime rail crowding records."""
    service: TransitService = _service(request, "transit")
    return await service.normalized_crowding("crowding", train_line)


@router.get(
    "/transit/crowding/forecast",
    tags=["transit"],
)
async def crowding_forecast_summary(
    request: Request,
    train_line: TrainLine | None = None,
) -> ApiResponse:
    """Return normalized 24-hour rail crowd forecasts."""
    service: TransitService = _service(request, "transit")
    return await service.normalized_crowding("forecast", train_line)
