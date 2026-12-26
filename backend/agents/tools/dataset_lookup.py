"""Look up validated dataset search parameters in the catalog."""

from __future__ import annotations

from typing import TYPE_CHECKING

from backend.features.datasets.models import DatasetSearchResponse, DatasetView

if TYPE_CHECKING:
    from backend.features.datasets.service import DatasetService


class DatasetLookupTool:
    """Translate a validated search into one lookup on the catalog service."""

    def __init__(self, datasets: DatasetService) -> None:
        """Bind the existing dataset service.

        Args:
            datasets: Service configured to search Data.gov.sg.

        Returns:
            None.

        Examples:
            >>> tool = DatasetLookupTool(datasets)  # doctest: +SKIP
        """
        self._datasets = datasets

    async def lookup(
        self,
        query: str,
        *,
        page: int,
        view: DatasetView | None,
    ) -> DatasetSearchResponse:
        """Look up metadata using only normalized search parameters.

        Args:
            query: Validated keyword query.
            page: Catalog page to request.
            view: Optional view suggestion for the workspace.

        Returns:
            Matching catalog metadata, pagination, and the optional view.

        Raises:
            DataSourceError: If the catalog service cannot fulfill the lookup.

        Examples:
            >>> await tool.lookup(  # doctest: +SKIP
            ...     "parks", page=1, view="map"
            ... )
        """
        matches = await self._datasets.lookup(query, page=page)
        return DatasetSearchResponse(
            status="ok", results=matches.results, next_page=matches.next_page, view=view
        )
