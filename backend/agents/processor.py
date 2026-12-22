"""Execute a validated catalog search without sending its results to a model."""

from __future__ import annotations

from typing import TYPE_CHECKING

from backend.features.datasets.models import DatasetSearchResponse, DatasetView

if TYPE_CHECKING:
    from backend.features.datasets.service import DatasetService


class DatasetProcessor:
    """Translate a validated search into one lookup on the local catalog service."""

    def __init__(self, datasets: DatasetService) -> None:
        """Bind the existing dataset service.

        Args:
            datasets: Service configured to search Data.gov.sg.

        Returns:
            None.

        Examples:
            >>> processor = DatasetProcessor(datasets)  # doctest: +SKIP
        """
        self._datasets = datasets

    async def lookup(
        self,
        query: str,
        *,
        page: int,
        format_filter: str | None,
        view: DatasetView | None,
    ) -> DatasetSearchResponse:
        """Look up metadata using only the normalized search parameters.

        Args:
            query: Validated keyword query.
            page: Catalog page to request.
            format_filter: Optional validated dataset format.
            view: Optional view suggestion for the workspace.

        Returns:
            Matching catalog metadata, pagination, and the optional view.

        Raises:
            DataSourceError: If the catalog service cannot fulfill the lookup.

        Examples:
            >>> await processor.lookup(  # doctest: +SKIP
            ...     "parks", page=1, format_filter="geojson", view="map"
            ... )
        """
        matches = await self._datasets.lookup(
            query, page=page, format_filter=format_filter
        )
        return DatasetSearchResponse(
            status="ok", results=matches.results, next_page=matches.next_page, view=view
        )
