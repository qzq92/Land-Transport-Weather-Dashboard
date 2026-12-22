"""Expose shared data-source errors and their FastAPI registration helper.

Importing these names from the package keeps exception handling consistent
across backend features.
"""

from backend.exceptions.errors import DataSourceError
from backend.exceptions.handlers import register_exception_handlers

__all__ = ["DataSourceError", "register_exception_handlers"]
