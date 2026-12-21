"""Healthcare wait-time endpoints."""

from fastapi import APIRouter, Request

from backend.contracts import ApiResponse
from backend.routes._shared import _service

router = APIRouter()


@router.get(
    "/healthcare/wait-times",
    tags=["healthcare"],
)
async def healthcare_wait_times(request: Request) -> ApiResponse:
    """Return official emergency-department queue estimates."""
    service = _service(request, "healthcare")
    return await service.wait_times()
