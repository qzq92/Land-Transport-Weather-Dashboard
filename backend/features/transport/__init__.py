"""Transport feature package and route aggregation."""

from fastapi import APIRouter

from backend.features.transport.resources import router as resources_router
from backend.features.transport.summary import router as summary_router

router = APIRouter()
router.include_router(resources_router)
router.include_router(summary_router)
