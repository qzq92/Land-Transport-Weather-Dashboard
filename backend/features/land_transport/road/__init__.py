"""Road transport routes within the land transport feature."""

from fastapi import APIRouter

from .resources import router as resources_router
from .summary import router as summary_router

router = APIRouter()
router.include_router(resources_router, prefix="/road")
router.include_router(summary_router)
