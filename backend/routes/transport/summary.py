"""Transport overview endpoint used by the main transport page."""

from fastapi import APIRouter, Request

from backend.contracts import ApiResponse
from backend.presenters import transport_view
from backend.routes._shared import _collect, _service
from backend.services import TransportService

router = APIRouter()


@router.get(
    "/transport",
    tags=["transport"],
)
async def transport_summary(request: Request) -> ApiResponse:
    """Combine live road feeds into the React transport view."""
    service: TransportService = _service(request, "transport")
    resources = ("taxis", "incidents", "carparks", "cameras", "vms")
    payloads, metadata = await _collect(
        {
            resource: lambda value=resource: service.resource(value)
            for resource in resources
        } | {"structures": service.vehicular_structures}
    )
    payloads["speed_cameras"] = {"value": list(service.speed_camera_records)}
    return ApiResponse(data=transport_view(payloads), meta=metadata)
