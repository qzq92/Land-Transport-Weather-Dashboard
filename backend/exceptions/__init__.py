"""Shared application exception types and FastAPI handlers."""

from backend.exceptions.errors import UpstreamError
from backend.exceptions.handlers import register_exception_handlers

__all__ = ["UpstreamError", "register_exception_handlers"]
