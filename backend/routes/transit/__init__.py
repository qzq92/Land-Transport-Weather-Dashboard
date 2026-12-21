"""Transit route aggregation."""

from fastapi import APIRouter

from backend.routes.transit.buses import router as buses_router
from backend.routes.transit.rail import router as rail_router

router = APIRouter()
router.include_router(buses_router)
router.include_router(rail_router)
