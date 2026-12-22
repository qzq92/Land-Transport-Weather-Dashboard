"""Expose the FastAPI application through the conventional ASGI entry point.

The module re-exports the default application for Uvicorn and ``create_app``
for callers that need to construct an application with custom settings.

Examples:
    Start the default application with Uvicorn:

    ```console
    uvicorn backend.main:app
    ```

    Construct an application programmatically:

    ```python
    from backend.main import create_app

    application = create_app()
    ```
"""

from backend.infra.startup.application import app, create_app

__all__ = ["app", "create_app"]
