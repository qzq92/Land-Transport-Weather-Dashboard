"""Transport overview endpoint used by the main transport page."""

from fastapi import APIRouter, Request

from backend.contracts import ApiResponse
from backend.features.shared.dependencies import _service
from backend.features.transport.service import TransportService

router = APIRouter()


@router.get(
    "/transport",
    tags=["transport"],
)
async def transport_summary(request: Request) -> ApiResponse:
    """Combine live road feeds into the transport view.

    The route delegates feed aggregation to the transport service.

    Args:
        request: FastAPI request used to access the transport service.

    Returns:
        The combined transport data.

    Examples:
        GET /transport
    """
    service: TransportService = _service(request, "transport")
    return await service.summary()
