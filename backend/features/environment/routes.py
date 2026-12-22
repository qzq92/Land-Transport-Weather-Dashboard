"""Environmental and public-health data endpoints."""

from typing import Literal

from fastapi import APIRouter, Request

from backend.contracts import ApiResponse
from backend.features.environment.service import EnvironmentService
from backend.features.shared.dependencies import _service

router = APIRouter()


@router.get(
    "/environment/indices/{metric}",
    tags=["environment"],
)
async def environment_index(
    request: Request,
    metric: Literal["psi", "uv", "wbgt"],
) -> ApiResponse:
    """Return the requested environmental index feed.

    The supported metrics are PSI, UV index, and wet-bulb globe temperature.

    Args:
        request: FastAPI request used to access the environment service.
        metric: Environmental measurement to retrieve.

    Returns:
        The requested index feed.

    Examples:
        GET /environment/indices/psi
    """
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
    """Return a disease-cluster GeoJSON dataset.

    The available cluster datasets cover dengue and zika.

    Args:
        request: FastAPI request used to access the environment service.
        disease: Disease whose cluster dataset to retrieve.

    Returns:
        The selected disease-cluster dataset.

    Examples:
        GET /environment/clusters/dengue
    """
    service: EnvironmentService = _service(request, "environment")
    return await service.clusters(disease)


@router.get(
    "/environment",
    tags=["environment"],
)
async def environment_summary(request: Request) -> ApiResponse:
    """Combine environmental indices and public-health clusters.

    The service assembles the environment summary for the dashboard.

    Args:
        request: FastAPI request used to access the environment service.

    Returns:
        The combined environmental and public-health data.

    Examples:
        GET /environment
    """
    service: EnvironmentService = _service(request, "environment")
    return await service.summary()
