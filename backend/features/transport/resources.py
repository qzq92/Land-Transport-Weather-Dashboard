"""Transport endpoints used by individual resource views."""

from typing import Annotated, Literal

from fastapi import APIRouter, Query, Request

from backend.contracts import ApiResponse
from backend.features.shared.dependencies import _service
from backend.features.transport.service import TransportService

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
    """Return EV chargers for a Singapore postal code.

    The route accepts a six-digit postal code and delegates the lookup to the
    transport service.

    Args:
        request: FastAPI request used to access the transport service.
        postal_code: Six-digit Singapore postal code for the lookup.

    Returns:
        EV charger data for the requested postal code.

    Examples:
        GET /transport/ev/chargers?postal_code=018956
    """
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
    """Return a selected road-transport resource.

    The resource can be cameras, incidents, travel times, taxis, car parks,
    variable-message signs, or faulty lights.

    Args:
        request: FastAPI request used to access the transport service.
        resource: Road-transport resource to retrieve.

    Returns:
        Data for the selected road-transport resource.

    Examples:
        GET /transport/cameras
    """
    service: TransportService = _service(request, "transport")
    return await service.presented_resource(resource)
