"""Rail service status and crowding endpoints."""

from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Request

from backend.contracts import ApiResponse
from backend.presenters import crowding_view, rail_status_view
from backend.routes._shared import _service
from backend.services import TransitService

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
