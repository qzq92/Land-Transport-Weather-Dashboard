"""Rail service status and crowding endpoints."""

from typing import Literal

from fastapi import APIRouter, Request

from backend.contracts import ApiResponse
from backend.features.shared.dependencies import _service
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
    """Return operational rail status for the dashboard banner.

    Args:
        request: FastAPI request used to access the transit service.

    Returns:
        The rail banner data.

    Examples:
        GET /transit/rail/banner
    """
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
    """Return a rail status, crowding, or forecast resource.

    A train line may be supplied to filter the selected resource.

    Args:
        request: FastAPI request used to access the transit service.
        resource: Rail data resource to retrieve.
        train_line: Optional rail line to filter by.

    Returns:
        Data for the selected rail resource.

    Examples:
        GET /transit/rail/status
    """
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
    """Return normalized realtime rail crowding records.

    When provided, the train line limits the records to that line.

    Args:
        request: FastAPI request used to access the transit service.
        train_line: Optional rail line to filter by.

    Returns:
        Normalized realtime crowding records.

    Examples:
        GET /transit/crowding?train_line=NSL
    """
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
    """Return normalized 24-hour rail crowd forecasts.

    When provided, the train line limits the forecasts to that line.

    Args:
        request: FastAPI request used to access the transit service.
        train_line: Optional rail line to filter by.

    Returns:
        Normalized 24-hour crowd forecasts.

    Examples:
        GET /transit/crowding/forecast?train_line=NSL
    """
    service: TransitService = _service(request, "transit")
    return await service.normalized_crowding("forecast", train_line)
