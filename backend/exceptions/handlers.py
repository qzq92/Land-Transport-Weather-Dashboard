"""FastAPI handlers for application-level exceptions."""

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from backend.exceptions.errors import UpstreamError


async def handle_upstream_error(
    _request: Request,
    error: Exception,
) -> JSONResponse:
    """Translate an upstream failure into a safe JSON API response."""
    if not isinstance(error, UpstreamError):
        raise TypeError("UpstreamError handler received an unexpected exception")
    return JSONResponse(
        status_code=error.status_code,
        content={"detail": error.detail},
    )


def register_exception_handlers(application: FastAPI) -> None:
    """Register application-level exception handlers with FastAPI."""
    application.add_exception_handler(UpstreamError, handle_upstream_error)
