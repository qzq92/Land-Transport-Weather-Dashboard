"""Land transport routes for the road and transit subdomains."""

from fastapi import APIRouter

from backend.features.land_transport.road import router as road_router
from backend.features.land_transport.transit import router as transit_router

router = APIRouter(prefix="/land-transport", tags=["land-transport"])
router.include_router(road_router)
router.include_router(transit_router)
