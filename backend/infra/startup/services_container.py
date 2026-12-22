"""Define the service registry owned by the application lifespan.

The registry provides route handlers with their initialized feature services
through ``application.state.services``.
"""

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
    """Hold the domain services assembled for an application.

    The lifespan constructs this immutable registry and publishes it as
    ``application.state.services`` for feature routes.

    Args:
        locations: Address search and nearby-location service.
        weather: Weather observations and forecast service.
        environment: Environmental index and disease-cluster service.
        healthcare: Hospital wait-time service.
        transport: Road transport and mobility service.
        transit: Bus and rail transit service.
        dashboard: Aggregated dashboard service.
        nearby: Nearby facilities and transit service.

    Examples:
        Access the registry from a request's application:

        ```python
        services: Services = request.app.state.services
        ```
    """

    locations: LocationService
    weather: WeatherService
    environment: EnvironmentService
    healthcare: HealthcareService
    transport: TransportService
    transit: TransitService
    dashboard: DashboardService
    nearby: NearbyService
