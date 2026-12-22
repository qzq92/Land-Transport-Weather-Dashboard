"""Dependencies shared by feature route modules."""

from typing import Any

from fastapi import HTTPException, Request, status


def _service(request: Request, name: str) -> Any:
    """Get a named service registered on the application state.

    Args:
        request: Current request whose application owns the service registry.
        name: Attribute name of the service in ``application.state.services``.

    Returns:
        The requested service instance.

    Raises:
        HTTPException: If the service registry is not initialized or the named
            service is unavailable.
    """
    try:
        return getattr(request.app.state.services, name)
    except AttributeError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Application services are not initialized",
        ) from error
