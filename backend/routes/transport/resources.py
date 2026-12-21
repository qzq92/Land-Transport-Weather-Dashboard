"""Transport endpoints used by individual resource views."""

from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request

from backend.contracts import ApiResponse
from backend.presenters import cameras_view, travel_times_view
from backend.routes._shared import _service
from backend.services import TransportService

PostalCode = Annotated[str, Query(pattern=r"^\d{6}$")]

router = APIRouter()


@router.get(
    "/transport/ev/chargers",
    tags=["transport"],
)
async def ev_chargers(
    request: Request,
    postal_code: PostalCode,
) -> ApiResponse:
    """Return EV chargers for a six-digit Singapore postal code."""
    service: TransportService = _service(request, "transport")
    return await service.ev_chargers(postal_code)


@router.get(
    "/transport/{resource}",
    tags=["transport"],
)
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
    """Return a road-transport resource."""
    service: TransportService = _service(request, "transport")
    response = await service.resource(resource)
    if resource == "cameras":
        return response.model_copy(update={"data": cameras_view(response.data)})
    if resource == "travel-times":
        return response.model_copy(update={"data": travel_times_view(response.data)})
    return response
