"""Check optional infrastructure and refresh startup datasets.

Redis connectivity is treated as optional, while speed-camera refresh failures
fall back to the bundled dataset so startup can continue.
"""

import asyncio
import logging

from redis.asyncio import Redis
from redis.exceptions import RedisError

from backend.exceptions import DataSourceError
from backend.features.land_transport.road.service import TransportService

logger = logging.getLogger(__name__)
STARTUP_SPEED_CAMERA_REFRESH_TIMEOUT_SECONDS = 5.0


async def check_redis(
    redis_url: str | None,
    timeout_seconds: float,
) -> tuple[Redis | None, str | None]:
    """Check Redis availability and return an optional client.

    Redis is optional: a missing URL or a failed connection returns no client,
    allowing the cache to run without Redis.

    Args:
        redis_url: Redis connection URL, or ``None`` to disable Redis.
        timeout_seconds: Maximum connect and ping time in seconds.

    Returns:
        A tuple of the connected Redis client, if available, and an error
        message when a configured Redis connection is unavailable.

    Examples:
        Disable Redis and receive an empty client/error pair:

        ```python
        redis_client, error = await check_redis(None, timeout_seconds=1.0)
        ```
    """
    if not redis_url:
        return None, None

    candidate = Redis.from_url(
        redis_url,
        socket_connect_timeout=timeout_seconds,
        socket_timeout=timeout_seconds,
    )
    try:
        await candidate.ping()
    except (RedisError, OSError, ValueError) as error:
        await candidate.aclose()
        return None, str(error)
    return candidate, None


async def refresh_speed_cameras(
    transport_service: TransportService,
    *,
    enabled: bool,
    request_timeout_seconds: float,
) -> None:
    """Refresh speed-camera data within a bounded startup time.

    A failed or timed-out refresh is logged and leaves the bundled snapshot in
    place so the application can continue starting.

    Args:
        transport_service: Service that fetches and validates camera records.
        enabled: Whether to attempt the refresh.
        request_timeout_seconds: Configured request timeout, capped by the
            startup-specific maximum.

    Returns:
        None.

    Examples:
        Attempt the startup refresh with the service's configured timeout:

        ```python
        await refresh_speed_cameras(
            transport_service,
            enabled=True,
            request_timeout_seconds=5.0,
        )
        ```
    """
    if not enabled:
        return

    try:
        record_count = await asyncio.wait_for(
            transport_service.refresh_speed_camera_records(),
            timeout=min(
                STARTUP_SPEED_CAMERA_REFRESH_TIMEOUT_SECONDS,
                request_timeout_seconds,
            ),
        )
        logger.info(
            "Refreshed speed-camera locations at startup",
            extra={"record_count": record_count},
        )
    except (TimeoutError, DataSourceError) as error:
        logger.warning(
            "Speed-camera refresh failed at startup; using bundled data",
            extra={"reason": str(error)},
        )
