"""Optional dependency and dataset checks performed during application startup."""

import asyncio
import logging

from redis.asyncio import Redis
from redis.exceptions import RedisError

from backend.exceptions import UpstreamError
from backend.features.transport.service import TransportService

logger = logging.getLogger(__name__)
STARTUP_SPEED_CAMERA_REFRESH_TIMEOUT_SECONDS = 5.0


async def check_redis(
    redis_url: str | None,
    timeout_seconds: float,
) -> tuple[Redis | None, str | None]:
    """Ping Redis and return its client, or the connection error if unavailable."""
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
    """Refresh speed-camera data within a startup time bound when enabled."""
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
    except (TimeoutError, UpstreamError) as error:
        logger.warning(
            "Speed-camera refresh failed at startup; using bundled data",
            extra={"reason": str(error)},
        )
