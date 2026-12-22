"""Translate application-level exceptions into consistent FastAPI responses.

The registered handlers keep transport-specific response formatting outside
feature services while exposing safe details for known data-source failures.
"""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from backend.exceptions.errors import DataSourceError


async def handle_data_source_error(
    _request: Request,
    error: Exception,
) -> JSONResponse:
    """Convert a data-source error into a safe JSON response.

    Args:
        _request: Request supplied by FastAPI; not needed to format this response.
        error: Exception raised while retrieving or validating source data.

    Returns:
        A JSON response containing the error detail and configured status code.

    Raises:
        TypeError: If the handler receives an exception other than
            ``DataSourceError``.

    Examples:
        Format a known data-source failure:

        ```python
        async def example() -> JSONResponse:
            request = Request({"type": "http"})
            return await handle_data_source_error(
                request,
                DataSourceError("Data source unavailable", status_code=503),
            )
        ```
    """
    if not isinstance(error, DataSourceError):
        raise TypeError(
            "DataSourceError handler received an unexpected exception"
        )
    return JSONResponse(
        status_code=error.status_code,
        content={"detail": error.detail},
    )


def register_exception_handlers(application: FastAPI) -> None:
    """Register data-source exception handling with a FastAPI application.

    Args:
        application: FastAPI application that should handle
            ``DataSourceError`` instances.

    Returns:
        None.

    Examples:
        Register the handler during application setup:

        ```python
        from fastapi import FastAPI
        from backend.exceptions import register_exception_handlers

        application = FastAPI()
        register_exception_handlers(application)
        ```
    """
    application.add_exception_handler(
        DataSourceError,
        handle_data_source_error,
    )
