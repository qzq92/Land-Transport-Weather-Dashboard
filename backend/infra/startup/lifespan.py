"""Build the FastAPI lifecycle that owns shared clients and domain services.

The lifespan creates request-wide resources once at startup, publishes them on
``application.state``, and closes owned client connections during shutdown.
"""

from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import cast

import httpx
from fastapi import FastAPI

from backend.conf.settings import Settings
from backend.infra.cache.redis import AsyncRedis, JsonCache
from backend.infra.http.http_client import HttpClient
from backend.infra.startup.checks import check_redis, refresh_speed_cameras
from backend.infra.startup.services_container import Services


def create_lifespan(
    settings: Settings,
    *,
    http_transport: httpx.AsyncBaseTransport | None = None,
    refresh_speed_cameras_on_startup: bool = True,
) -> Callable[[FastAPI], AbstractAsyncContextManager[None]]:
    """Configure the application lifespan for shared backend resources.

    The returned context-manager factory is passed to FastAPI and runs for the
    application's startup/shutdown cycle. Startup creates a pooled HTTP client,
    checks optional Redis availability, builds the shared cache and service
    registry, and can refresh the speed-camera dataset before requests begin.
    During shutdown, the lifespan closes the HTTP and Redis clients it created.

    Args:
        settings: Application configuration for upstream requests, Redis, and
            caching.
        http_transport: Optional HTTPX transport override, useful for supplying
            a mock transport in tests.
        refresh_speed_cameras_on_startup: Whether to attempt the bounded
            speed-camera data refresh before serving requests.

    Returns:
        An async context-manager factory suitable for ``FastAPI(lifespan=...)``.

    Examples:
        Attach the managed resource lifecycle to a FastAPI application:

        ```python
        from fastapi import FastAPI
        from backend.conf.settings import get_settings

        application = FastAPI(lifespan=create_lifespan(get_settings()))
        ```
    """

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        """Create resources for requests, then release them at shutdown.

        All domain services share this lifespan's HTTP client and cache. The
        assembled ``Services`` registry is exposed as ``application.state.services``
        for request handlers; the Redis client and its initial connection error
        are also kept on application state for cache and readiness reporting.

        Args:
            application: FastAPI application receiving the shared service
                registry and client state.

        Returns:
            None after the application finishes serving requests.
        """
        timeout = httpx.Timeout(settings.http_timeout_seconds)
        limits = httpx.Limits(
            max_connections=settings.http_max_connections,
            max_keepalive_connections=settings.http_max_keepalive_connections,
        )
        http_client = httpx.AsyncClient(
            timeout=timeout,
            limits=limits,
            follow_redirects=True,
            transport=http_transport,
            headers={"User-Agent": "lta-transport-dashboard-api/1.0"},
        )
        application.state.http_client = http_client

        # Redis can be optional; check_redis returns None when it is disabled
        # or unreachable, allowing the cache to bypass Redis.
        redis_client, redis_error = await check_redis(
            settings.redis_url,
            settings.redis_timeout_seconds,
        )
        application.state.redis = redis_client
        application.state.redis_error = redis_error

        cache = JsonCache(cast(AsyncRedis | None, redis_client), settings)
        upstream = HttpClient(http_client)

        # Import services inside the lifespan to defer application wiring until
        # startup, while keeping their shared dependencies explicit below.
        from backend.agents.orchestrator import DatasetOrchestrator
        from backend.features.dashboard.service import DashboardService
        from backend.features.datasets.service import DatasetService
        from backend.features.environment.service import EnvironmentService
        from backend.features.healthcare.service import HealthcareService
        from backend.features.land_transport.road.service import TransportService
        from backend.features.land_transport.transit.service import TransitService
        from backend.features.locations.service import LocationService
        from backend.features.nearby.service import NearbyService
        from backend.features.weather.service import WeatherService

        transport_service = TransportService(upstream, cache, settings)
        location_service = LocationService(upstream, cache, settings)
        weather_service = WeatherService(upstream, cache, settings)
        environment_service = EnvironmentService(upstream, cache, settings)
        healthcare_service = HealthcareService(upstream, cache, settings)
        transit_service = TransitService(upstream, cache, settings)
        dataset_service = DatasetService(upstream, cache, settings)

        # Refresh the bundled speed-camera data from its upstream source before
        # requests are served; the check handles timeout/failure fallback.
        await refresh_speed_cameras(
            transport_service,
            enabled=refresh_speed_cameras_on_startup,
            request_timeout_seconds=settings.http_timeout_seconds,
        )

        application.state.services = Services(
            locations=location_service,
            weather=weather_service,
            environment=environment_service,
            healthcare=healthcare_service,
            transport=transport_service,
            transit=transit_service,
            datasets=dataset_service,
            dataset_orchestrator=DatasetOrchestrator(
                dataset_service, http_client, settings
            ),
            dashboard=DashboardService(
                weather_service,
                environment_service,
                transport_service,
                transit_service,
            ),
            nearby=NearbyService(
                location_service,
                transit_service,
                transport_service,
            ),
        )
        try:
            yield
        finally:
            await http_client.aclose()
            if redis_client is not None:
                await redis_client.aclose()

    return lifespan
