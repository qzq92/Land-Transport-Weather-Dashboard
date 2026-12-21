"""Environmental and public-health data endpoints."""

from typing import Literal

from fastapi import APIRouter, Request

from backend.contracts import ApiResponse
from backend.features._shared import _service
from backend.features.environment.service import EnvironmentService

router = APIRouter()


@router.get(
    "/environment/indices/{metric}",
    tags=["environment"],
)
async def environment_index(
    request: Request,
    metric: Literal["psi", "uv", "wbgt"],
) -> ApiResponse:
    """Return a PSI, UV, or WBGT feed."""
    service: EnvironmentService = _service(request, "environment")
    return await service.index(metric)


@router.get(
    "/environment/clusters/{disease}",
    tags=["environment"],
)
async def disease_clusters(
    request: Request,
    disease: Literal["dengue", "zika"],
) -> ApiResponse:
    """Return a disease-cluster GeoJSON dataset."""
    service: EnvironmentService = _service(request, "environment")
    return await service.clusters(disease)


@router.get(
    "/environment",
    tags=["environment"],
)
async def environment_summary(request: Request) -> ApiResponse:
    """Combine environmental indices and public-health clusters."""
    service: EnvironmentService = _service(request, "environment")
    return await service.summary()
