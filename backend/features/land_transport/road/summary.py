"""Transport overview endpoint used by the main transport page."""

from fastapi import APIRouter, Request

from backend.contracts import ApiResponse
from backend.features.shared.dependencies import _service

from .service import TransportService

router = APIRouter()


@router.get("/road")
async def transport_summary(request: Request) -> ApiResponse:
    """Combine live road feeds into the transport view.

    The route delegates feed aggregation to the transport service.

    Args:
        request: FastAPI request used to access the transport service.

    Returns:
        The combined transport data.

    Examples:
        GET /land-transport/road
    """
    service: TransportService = _service(request, "transport")
    return await service.summary()
