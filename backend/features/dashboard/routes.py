"""Aggregated dashboard endpoint."""

from fastapi import APIRouter, Request

from backend.contracts import DashboardResponse
from backend.features._shared import _service
from backend.features.dashboard.service import DashboardService

router = APIRouter()


@router.get(
    "/dashboard",
    tags=["dashboard"],
)
async def dashboard(request: Request) -> DashboardResponse:
    """Aggregate key dashboard feeds with partial-failure semantics."""
    service: DashboardService = _service(request, "dashboard")
    return await service.get_dashboard()
