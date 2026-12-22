"""Feature packages and the application-wide API router."""

from fastapi import APIRouter

from backend.features.dashboard.routes import router as dashboard_router
from backend.features.datasets.routes import router as datasets_router
from backend.features.environment.routes import router as environment_router
from backend.features.healthcare.routes import router as healthcare_router
from backend.features.land_transport import router as land_transport_router
from backend.features.locations.routes import router as locations_router
from backend.features.nearby.routes import router as nearby_router
from backend.features.system_health.routes import router as system_health_router
from backend.features.weather.routes import router as weather_router

router = APIRouter()

for domain_router in (
    system_health_router,
    locations_router,
    nearby_router,
    weather_router,
    environment_router,
    healthcare_router,
    land_transport_router,
    dashboard_router,
    datasets_router,
):
    router.include_router(domain_router)
