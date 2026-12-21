"""Environmental and public-health data endpoints."""

from typing import Literal

from fastapi import APIRouter, Request

from backend.contracts import ApiResponse
from backend.presenters import environment_view, health_clusters_view
from backend.routes._shared import _collect, _service
from backend.services import EnvironmentService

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
    metrics = ("psi", "uv", "wbgt")
    payloads, metadata = await _collect(
        {
            **{
                metric: lambda value=metric: service.index(value)
                for metric in metrics
            },
            "dengue": lambda: service.clusters("dengue"),
            "zika": lambda: service.clusters("zika"),
        }
    )
    environment_data = environment_view(
        {metric: payloads.get(metric, {}) for metric in metrics}
    )
    environment_data["clusters"] = health_clusters_view(
        {
            disease: payloads.get(disease, {})
            for disease in ("dengue", "zika")
        }
    )
    return ApiResponse(data=environment_data, meta=metadata)
