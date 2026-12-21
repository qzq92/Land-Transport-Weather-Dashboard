"""Lifespan-owned domain service registry."""

from dataclasses import dataclass

from backend.features.dashboard.service import DashboardService
from backend.features.environment.service import EnvironmentService
from backend.features.healthcare.service import HealthcareService
from backend.features.locations.service import LocationService
from backend.features.nearby.service import NearbyService
from backend.features.transit.service import TransitService
from backend.features.transport.service import TransportService
from backend.features.weather.service import WeatherService


@dataclass(frozen=True, slots=True)
class Services:
    """Domain services available on ``application.state.services``."""

    locations: LocationService
    weather: WeatherService
    environment: EnvironmentService
    healthcare: HealthcareService
    transport: TransportService
    transit: TransitService
    dashboard: DashboardService
    nearby: NearbyService
