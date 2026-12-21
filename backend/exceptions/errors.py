"""Application-level exceptions exposed through the API."""


class UpstreamError(Exception):
    """Safe error raised when an external provider cannot serve a request."""

    def __init__(self, detail: str, status_code: int = 502) -> None:
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code
