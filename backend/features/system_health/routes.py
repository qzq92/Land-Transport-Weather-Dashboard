"""System health and readiness endpoints."""

from fastapi import APIRouter, Request, Response, status
from redis.exceptions import RedisError

from backend.contracts import HealthComponent, HealthResponse

router = APIRouter()


@router.get("/health/live", tags=["system-health"])
async def liveness() -> HealthResponse:
    """Report that the API process can serve requests.

    This liveness check does not inspect downstream dependencies.

    Returns:
        A health response with the API component marked up.

    Examples:
        GET /health/live
    """
    return HealthResponse(
        status="ok",
        components={"api": HealthComponent(status="up")},
    )


@router.get("/health/ready", tags=["system-health"])
async def readiness(request: Request, response: Response) -> HealthResponse:
    """Report whether required lifespan-owned dependencies are usable.

    The response status is set to 503 when the HTTP client is unavailable or
    a required Redis dependency is not ready.

    Args:
        request: FastAPI request providing application settings and clients.
        response: FastAPI response whose status code reflects readiness.

    Returns:
        Component health details and the overall readiness status.

    Examples:
        GET /health/ready
    """
    settings = request.app.state.settings
    http_client = getattr(request.app.state, "http_client", None)
    http_ready = http_client is not None and not http_client.is_closed
    components: dict[str, HealthComponent] = {
        "http": HealthComponent(
            status="up" if http_ready else "down",
            detail=None if http_ready else "HTTP client is unavailable",
        )
    }

    redis_client = getattr(request.app.state, "redis", None)
    redis_error = getattr(request.app.state, "redis_error", None)
    if not settings.redis_url:
        components["redis"] = HealthComponent(status="disabled")
    elif redis_client is None:
        components["redis"] = HealthComponent(
            status="down" if settings.redis_required else "degraded",
            detail=redis_error or "Redis is unavailable",
        )
    else:
        try:
            await redis_client.ping()
            components["redis"] = HealthComponent(status="up")
        except (RedisError, OSError) as error:
            redis_client = None
            components["redis"] = HealthComponent(
                status="down" if settings.redis_required else "degraded",
                detail=str(error),
            )

    ready = http_ready and not (
        settings.redis_required and redis_client is None
    )
    if not ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
    return HealthResponse(
        status="ok" if ready else "not_ready",
        components=components,
    )
