"""Dataset discovery and previews for the visualisation workspace."""

from typing import TYPE_CHECKING, Annotated

from backend.features.datasets.models import (
    DATASET_ID_PATTERN,
    DatasetPreview,
    DatasetSearchRequest,
    DatasetSearchResponse,
)
from backend.features.shared.dependencies import _service
from fastapi import APIRouter, Path, Request

if TYPE_CHECKING:
    from backend.agents.orchestrator import DatasetOrchestrator
    from backend.features.datasets.service import DatasetService

router = APIRouter(prefix="/datasets", tags=["datasets"])


@router.post("/search")
async def search_datasets(
    payload: DatasetSearchRequest,
    request: Request,
) -> DatasetSearchResponse:
    """Search catalog metadata without downloading dataset content.

    Args:
        payload: Query, search mode, and starting catalog page.
        request: FastAPI request providing the dataset and assistant services.

    Returns:
        Catalog matches or a terminal assistant response.

    Examples:
        POST /datasets/search with ``{"query": "parks", "mode": "keyword"}``.
    """
    if payload.mode == "assisted":
        orchestrator: DatasetOrchestrator = _service(request, "dataset_orchestrator")
        return await orchestrator.search(payload.query, page=payload.page)

    datasets: DatasetService = _service(request, "datasets")
    results = await datasets.lookup(payload.query, page=payload.page)
    return DatasetSearchResponse(
        status="ok", results=results.results, next_page=results.next_page
    )


@router.get("/{dataset_id}/preview")
async def dataset_preview(
    dataset_id: Annotated[str, Path(pattern=DATASET_ID_PATTERN)],
    request: Request,
) -> DatasetPreview:
    """Fetch a bounded preview for the selected dataset.

    Args:
        dataset_id: Data.gov.sg identifier selected by the user.
        request: FastAPI request providing the dataset service.

    Returns:
        A preview and coverage information, or a link for unsupported formats.

    Examples:
        GET /datasets/d_99b71f5d34cf57a3a592fbfdef1f42b6/preview
    """
    datasets: DatasetService = _service(request, "datasets")
    return await datasets.preview(dataset_id)
