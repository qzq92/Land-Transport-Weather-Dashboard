"""Define application-level errors shared across backend features.

These exceptions carry safe API details without depending on FastAPI response
types, allowing feature and infrastructure code to raise them directly.
"""


class DataSourceError(Exception):
    """Safe error raised when a data source cannot provide usable data.

    Args:
        detail: Safe description of the failure for the API response.
        status_code: HTTP status code to return for the failure.

    Examples:
        Raise a service-unavailable error when a data source is not configured:

        ```python
        raise DataSourceError("Data source is not configured", 503)
        ```
    """

    def __init__(self, detail: str, status_code: int = 502) -> None:
        """Initialize a data-source error with its API response details.

        Args:
            detail: Safe description of the failure.
            status_code: HTTP status code associated with the failure.

        Returns:
            None.

        Examples:
            Create an error for an unavailable data source:

            ```python
            error = DataSourceError("Data source unavailable", status_code=503)
            ```
        """
        super().__init__(detail)
        self.detail = detail
        self.status_code = status_code
