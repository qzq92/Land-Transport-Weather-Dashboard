"""Healthcare wait-time endpoints."""

from fastapi import APIRouter, Request

from backend.contracts import ApiResponse
from backend.features.healthcare.service import HealthcareService
from backend.features.shared.dependencies import _service

router = APIRouter()


@router.get(
    "/healthcare/wait-times",
    tags=["healthcare"],
)
async def healthcare_wait_times(request: Request) -> ApiResponse:
    """Return official emergency-department queue estimates.

    The route delegates retrieval and response formatting to the healthcare
    service.

    Args:
        request: FastAPI request used to access the healthcare service.

    Returns:
        Emergency-department wait-time data.

    Examples:
        GET /healthcare/wait-times
    """
    service: HealthcareService = _service(request, "healthcare")
    return await service.wait_times()
