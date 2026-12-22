"""FastAPI application factory and API-level configuration."""

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.conf.settings import Settings, get_settings
from backend.exceptions import register_exception_handlers
from backend.features import router
from backend.infra.startup.lifespan import create_lifespan


def create_app(
    settings: Settings | None = None,
    *,
    http_transport: httpx.AsyncBaseTransport | None = None,
    refresh_speed_cameras_on_startup: bool = True,
) -> FastAPI:
    """Build the FastAPI application and wire its shared infrastructure.

    When settings are omitted, they are loaded from the application's standard
    environment configuration. The returned app includes the feature router,
    CORS middleware, exception handlers, and managed resource lifespan.

    Args:
        settings: Optional application configuration override.
        http_transport: Optional HTTPX transport override, primarily for tests.
        refresh_speed_cameras_on_startup: Whether to refresh the bundled
            speed-camera data before serving requests.

    Returns:
        The configured FastAPI application.

    Examples:
        Create the application using environment-backed settings:

        ```python
        application = create_app()
        ```
    """
    resolved_settings = settings or get_settings()
    application = FastAPI(
        title=resolved_settings.app_name,
        version="1.0.0",
        lifespan=create_lifespan(
            resolved_settings,
            http_transport=http_transport,
            refresh_speed_cameras_on_startup=refresh_speed_cameras_on_startup,
        ),
        docs_url=f"{resolved_settings.api_prefix}/docs",
        openapi_url=f"{resolved_settings.api_prefix}/openapi.json",
        redoc_url=None,
    )
    application.state.settings = resolved_settings
    application.add_middleware(
        CORSMiddleware,
        allow_origins=resolved_settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Accept", "Authorization", "Content-Type"],
    )

    register_exception_handlers(application)
    application.include_router(router, prefix=resolved_settings.api_prefix)
    return application


app = create_app()
