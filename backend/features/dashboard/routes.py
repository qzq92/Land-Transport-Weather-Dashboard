"""Aggregated dashboard endpoint."""

from fastapi import APIRouter, Request

from backend.contracts import DashboardResponse
from backend.features.dashboard.service import DashboardService
from backend.features.shared.dependencies import _service

router = APIRouter()


@router.get(
    "/dashboard",
    tags=["dashboard"],
)
async def dashboard(request: Request) -> DashboardResponse:
    """Aggregate key dashboard feeds with partial-failure semantics.

    The dashboard service combines the feeds while allowing partial results
    when an individual feed is unavailable.

    Args:
        request: FastAPI request used to access the dashboard service.

    Returns:
        The aggregated dashboard response.

    Examples:
        GET /dashboard
    """
    service: DashboardService = _service(request, "dashboard")
    return await service.get_dashboard()
