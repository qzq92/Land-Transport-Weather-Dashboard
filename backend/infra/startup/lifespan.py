"""FastAPI lifespan setup for shared clients and domain services."""

from collections.abc import AsyncIterator, Callable
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from typing import cast

import httpx
from fastapi import FastAPI

from backend.conf.settings import Settings
from backend.redis.cache import AsyncRedis, JsonCache
from backend.services_container import Services
from backend.startup.checks import check_redis, refresh_speed_cameras
from backend.upstream import UpstreamClient


def create_lifespan(
    settings: Settings,
    *,
    http_transport: httpx.AsyncBaseTransport | None = None,
    refresh_speed_cameras_on_startup: bool = True,
) -> Callable[[FastAPI], AbstractAsyncContextManager[None]]:
    """Create the lifespan that owns shared HTTP, Redis, cache, and services."""

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        """Create and close resources shared by API requests."""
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

        redis_client, redis_error = await check_redis(
            settings.redis_url,
            settings.redis_timeout_seconds,
        )
        application.state.redis = redis_client
        application.state.redis_error = redis_error

        cache = JsonCache(cast(AsyncRedis | None, redis_client), settings)
        upstream = UpstreamClient(http_client)
        from backend.features.dashboard.service import DashboardService
        from backend.features.environment.service import EnvironmentService
        from backend.features.healthcare.service import HealthcareService
        from backend.features.locations.service import LocationService
        from backend.features.nearby.service import NearbyService
        from backend.features.transit.service import TransitService
        from backend.features.transport.service import TransportService
        from backend.features.weather.service import WeatherService

        transport_service = TransportService(upstream, cache, settings)
        location_service = LocationService(upstream, cache, settings)
        weather_service = WeatherService(upstream, cache, settings)
        environment_service = EnvironmentService(upstream, cache, settings)
        healthcare_service = HealthcareService(upstream, cache, settings)
        transit_service = TransitService(upstream, cache, settings)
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
