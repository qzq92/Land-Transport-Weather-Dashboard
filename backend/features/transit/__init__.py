"""Transit feature package and route aggregation."""

from fastapi import APIRouter

from backend.features.transit.buses import router as buses_router
from backend.features.transit.rail import router as rail_router

router = APIRouter()
router.include_router(buses_router)
router.include_router(rail_router)
