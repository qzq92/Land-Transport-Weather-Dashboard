"""Public transit routes within the land transport feature."""

from fastapi import APIRouter

from .buses import router as buses_router
from .rail import router as rail_router

router = APIRouter(prefix="/transit")
router.include_router(buses_router)
router.include_router(rail_router)
