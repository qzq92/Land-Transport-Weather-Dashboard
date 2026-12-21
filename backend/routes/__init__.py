"""Aggregate top-level and nested UI-domain routers for FastAPI."""

from fastapi import APIRouter

from backend.routes.dashboard import router as dashboard_router
from backend.routes.environment import router as environment_router
from backend.routes.health import router as health_router
from backend.routes.healthcare import router as healthcare_router
from backend.routes.locations import router as locations_router
from backend.routes.transit import router as transit_router
from backend.routes.transport import router as transport_router
from backend.routes.weather import router as weather_router

router = APIRouter()

for domain_router in (
    health_router,
    locations_router,
    weather_router,
    environment_router,
    healthcare_router,
    transport_router,
    transit_router,
    dashboard_router,
):
    router.include_router(domain_router)
