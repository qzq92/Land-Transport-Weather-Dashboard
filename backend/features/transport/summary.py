"""Transport overview endpoint used by the main transport page."""

from fastapi import APIRouter, Request

from backend.contracts import ApiResponse
from backend.features._shared import _service
from backend.features.transport.service import TransportService

router = APIRouter()


@router.get(
    "/transport",
    tags=["transport"],
)
async def transport_summary(request: Request) -> ApiResponse:
    """Combine live road feeds into the React transport view."""
    service: TransportService = _service(request, "transport")
    return await service.summary()
