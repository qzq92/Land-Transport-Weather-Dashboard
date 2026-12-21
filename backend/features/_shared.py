"""Helpers shared by feature route modules."""

from fastapi import HTTPException, Request, status


def _service(request: Request, name: str):
    try:
        return getattr(request.app.state.services, name)
    except AttributeError as error:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Application services are not initialized",
        ) from error
