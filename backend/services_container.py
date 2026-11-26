"""Lifespan-owned domain service registry."""

from dataclasses import dataclass

from backend.services import (
    EnvironmentService,
    HealthcareService,
    LocationService,
    TransitService,
    TransportService,
    WeatherService,
)


@dataclass(frozen=True, slots=True)
class Services:
    """Domain services available on ``application.state.services``."""

    locations: LocationService
    weather: WeatherService
    environment: EnvironmentService
    healthcare: HealthcareService
    transport: TransportService
    transit: TransitService
