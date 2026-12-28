"""Discover official Data.gov.sg datasets and preview selected records."""

import re
from functools import partial
from typing import Any
from urllib.parse import urlsplit

import httpx
from backend.exceptions import DataSourceError
from backend.features.datasets.models import (
    DATASET_ID_PATTERN,
    CatalogResults,
    DatasetPreview,
    DatasetSummary,
)
from backend.features.datasets.preview_data import (
    PreviewUnavailable,
    csv_preview,
    geojson_preview,
)
from backend.features.datasets.spatial_download import (
    MAX_GEOJSON_BYTES,
    spatial_payload,
    table_payload,
)
from backend.features.shared.provider import ProviderService

_CATALOG_API = "https://api-production.data.gov.sg/v2/public/api/datasets"
_DATASTORE_API = "https://data.gov.sg/api/action/datastore_search"
_CATALOG_HOST = "data.gov.sg"
_CATALOG_ORIGIN = f"https://{_CATALOG_HOST}"
_DATASET_ID = re.compile(DATASET_ID_PATTERN, re.IGNORECASE | re.ASCII)
_DATASET_PATH = re.compile(
    r"/(?:collections/[0-9]+/)?datasets/(d_[0-9a-f]{32})/view/?",
    re.IGNORECASE | re.ASCII,
)
_PAGES_PER_SEARCH = 3
_CSV_ROW_LIMIT = 200
_CATALOG_TTL_SECONDS = 3600
_CATALOG_TOKEN = re.compile(r"[^\W_]+")
_CATALOG_STOP_WORDS = frozenset(
    {
        "a", "an", "and", "are", "as", "at", "be", "by", "can", "could",
        "data", "dataset", "datasets", "display", "find", "for", "from",
        "get", "i", "in", "is", "it", "me", "of", "on", "or", "please",
        "search", "show", "that", "the", "to", "use", "want", "with", "would", "you",
    }
)
_LIVE_ROUTES = {
    "d_983804de2bc016f53e44031d85d1ec8a": "/land-transport/road",
    "d_dbfabf16158d1b0e1c420627c0819168": "/environment",
    "d_a3c783f11d79ff7feb8856f762ccf2c5": "/environment",
    "d_418e9ac3414fd927b7405631e0a7bc82": "/weather/realtime",
}


class DatasetService(ProviderService):
    """Look up metadata and preview only explicitly requested dataset content.

    Examples:
        >>> datasets = DatasetService(upstream, cache, settings)
        >>> matches = await datasets.lookup("parks")
    """

    async def lookup(
        self, query: str, *, page: int = 1, format_filter: str | None = None
    ) -> CatalogResults:
        """Find matches in a small batch of catalog pages or by exact locator.

        Args:
            query: Search terms, a dataset ID, or an official dataset view URL.
            page: First one-based upstream catalog page to search.
            format_filter: Optional case-insensitive exact format filter.

        Returns:
            Summaries ranked within the scanned pages, and the next unscanned
            page when more catalog pages are available.

        Raises:
            DataSourceError: If the provider cannot supply usable metadata.

        Examples:
            >>> matches = await datasets.lookup("parks", format_filter="geojson")
        """
        query = query.strip()
        selected_format = (format_filter or "").strip().casefold()
        dataset_id = _dataset_id(query)
        if dataset_id is not None:
            return await self._exact_lookup(dataset_id, selected_format)

        terms = _catalog_tokens(query) - _CATALOG_STOP_WORDS
        if not terms or "://" in query:
            return CatalogResults()
        return await self._search_pages(terms, max(page, 1), selected_format)

    async def preview(self, dataset_id: str) -> DatasetPreview:
        """Return tabular or spatial data bounded to a single selected dataset.

        Args:
            dataset_id: Data.gov.sg dataset ID, not a URL.

        Returns:
            A bounded sample, or an explanation with the official dataset link.

        Raises:
            DataSourceError: If the dataset does not exist or metadata fails.

        Examples:
            >>> sample = await datasets.preview("d_99b71f5d34cf57a3a592fbfdef1f42b6")
        """
        if _DATASET_ID.fullmatch(dataset_id) is None:
            raise DataSourceError("Invalid Data.gov.sg dataset identifier", 400)
        dataset, size = await self._metadata(dataset_id.lower())
        if dataset.format not in {"CSV", "GEOJSON"}:
            return DatasetPreview(
                dataset=dataset,
                message="This format cannot be previewed. Open the official dataset.",
            )
        try:
            cached = await self.cache.get_or_fetch(
                "datasets:preview",
                {"id": dataset.dataset_id, "updated_at": dataset.updated_at},
                lambda: self._fetch_preview(dataset, size),
            )
        except PreviewUnavailable as error:
            return DatasetPreview(
                dataset=dataset, truncated=error.oversized, message=str(error)
            )
        return DatasetPreview(dataset=dataset, **cached.data)

    async def _exact_lookup(
        self, dataset_id: str, selected_format: str
    ) -> CatalogResults:
        try:
            dataset, _ = await self._metadata(dataset_id)
        except DataSourceError as error:
            if error.status_code != 404:
                raise
            return CatalogResults()
        if selected_format and dataset.format.casefold() != selected_format:
            return CatalogResults()
        return CatalogResults(results=[dataset])

    async def _search_pages(
        self, terms: set[str], page: int, selected_format: str
    ) -> CatalogResults:
        matches: dict[str, tuple[tuple[int, int, int], DatasetSummary]] = {}
        next_page = page + _PAGES_PER_SEARCH
        for current in range(page, page + _PAGES_PER_SEARCH):
            cached = await self.cache.get_or_fetch(
                "datasets:catalog-page",
                {"page": current},
                partial(self._catalog_page, current),
                ttl_seconds=_CATALOG_TTL_SECONDS,
            )
            for record in cached.data["datasets"]:
                dataset = self._summary(record)
                score = _catalog_score(dataset, terms, selected_format)
                if score[0]:
                    matches.setdefault(dataset.dataset_id, (score, dataset))
            if current >= cached.data["pages"]:
                return CatalogResults(results=_ranked_datasets(matches))
        return CatalogResults(
            results=_ranked_datasets(matches), next_page=next_page
        )

    async def _catalog_page(self, page: int) -> dict[str, Any]:
        data = _provider_data(
            await self.upstream.get_json(
                _CATALOG_API, params={"page": page}, headers=self.data_gov_headers()
            )
        )
        datasets, pages = data.get("datasets"), data.get("pages")
        if not isinstance(datasets, list) or type(pages) is not int or pages < 0:
            raise DataSourceError("Data.gov.sg returned an invalid catalog page")
        return {
            "pages": pages,
            "datasets": [
                _metadata_record(item)
                for item in datasets
                if _active_catalog_item(item)
            ],
        }

    async def _metadata(self, dataset_id: str) -> tuple[DatasetSummary, int | None]:
        cached = await self.cache.get_or_fetch(
            "datasets:metadata",
            {"id": dataset_id},
            lambda: self._fetch_metadata(dataset_id),
            ttl_seconds=_CATALOG_TTL_SECONDS,
        )
        return self._summary(cached.data), cached.data["size"]

    async def _fetch_metadata(self, dataset_id: str) -> dict[str, Any]:
        try:
            payload = await self.upstream.get_json(
                f"{_CATALOG_API}/{dataset_id}/metadata", headers=self.data_gov_headers()
            )
        except DataSourceError as error:
            cause = error.__cause__
            if (
                isinstance(cause, httpx.HTTPStatusError)
                and cause.response.status_code == 404
            ):
                raise DataSourceError("Data.gov.sg dataset not found", 404) from None
            raise
        data = _provider_data(payload)
        if not _valid_metadata(data) or data["datasetId"].lower() != dataset_id:
            raise DataSourceError("Data.gov.sg returned invalid dataset metadata")
        return _metadata_record(data)

    async def _fetch_preview(
        self, dataset: DatasetSummary, size: int | None
    ) -> dict[str, Any]:
        if dataset.format == "CSV":
            payload = await table_payload(
                self.upstream,
                _DATASTORE_API,
                params={"resource_id": dataset.dataset_id, "limit": _CSV_ROW_LIMIT},
                headers=self.data_gov_headers(),
                timeout_seconds=self.settings.http_timeout_seconds,
            )
            preview = csv_preview(dataset, payload, _CSV_ROW_LIMIT)
        else:
            if size is not None and size > MAX_GEOJSON_BYTES:
                raise PreviewUnavailable(
                    "The GeoJSON file is too large to preview.", oversized=True
                )
            payload = await spatial_payload(
                self.upstream,
                dataset.dataset_id,
                headers=self.data_gov_headers(),
                timeout_seconds=self.settings.http_timeout_seconds,
            )
            preview = geojson_preview(dataset, payload)
        return preview.model_dump(exclude={"dataset"})

    @staticmethod
    def _summary(record: dict[str, Any]) -> DatasetSummary:
        dataset_id = record["dataset_id"]
        return DatasetSummary(
            dataset_id=dataset_id,
            title=record["title"],
            agency=record["agency"],
            format=record["format"],
            updated_at=record["updated_at"],
            source_url=f"{_CATALOG_ORIGIN}/datasets/{dataset_id}/view",
            live_url=_LIVE_ROUTES.get(dataset_id),
        )


def _dataset_id(query: str) -> str | None:
    """Extract a supported locator without using its URL for provider requests."""
    if _DATASET_ID.fullmatch(query):
        return query.lower()
    try:
        url = urlsplit(query)
    except ValueError:
        return None
    if url.scheme != "https" or url.netloc.casefold() != _CATALOG_HOST:
        return None
    match = _DATASET_PATH.fullmatch(url.path)
    return match[1].lower() if match else None


def _provider_data(payload: Any) -> dict[str, Any]:
    """Accept documented and live success codes without surfacing upstream text."""
    if isinstance(payload, dict) and payload.get("code") in (0, 1):
        data = payload.get("data")
        if isinstance(data, dict):
            return data
    raise DataSourceError("Data.gov.sg returned an invalid metadata response")


def _valid_metadata(item: Any) -> bool:
    """Require the minimum official fields needed for a reliable summary."""
    return (
        isinstance(item, dict)
        and isinstance(item.get("datasetId"), str)
        and _DATASET_ID.fullmatch(item["datasetId"]) is not None
        and _optional_text(item.get("name")) is not None
        and _optional_text(item.get("format")) is not None
    )


def _active_catalog_item(item: Any) -> bool:
    """Exclude catalog items marked inactive or deprecated."""
    return (
        _valid_metadata(item)
        and item.get("status", "active") == "active"
        and item.get("isDeprecated") is not True
    )


def _metadata_record(item: dict[str, Any]) -> dict[str, Any]:
    """Keep only reusable summary data and the optional download size."""
    size = item.get("datasetSize")
    return {
        "dataset_id": item["datasetId"].lower(),
        "title": item["name"].strip(),
        "agency": _optional_text(item.get("managedByAgencyName"))
        or _optional_text(item.get("managedBy")),
        "format": item["format"].strip().upper(),
        "updated_at": _optional_text(item.get("lastUpdatedAt")),
        "size": size if type(size) is int and size >= 0 else None,
    }


def _optional_text(value: Any) -> str | None:
    """Normalize optional text without stringifying arbitrary payloads."""
    return value.strip() or None if isinstance(value, str) else None


def _catalog_tokens(text: str) -> set[str]:
    """Extract unique case-insensitive words for lexical matching."""
    return set(_CATALOG_TOKEN.findall(text.casefold()))


def _catalog_score(
    dataset: DatasetSummary, terms: set[str], selected_format: str
) -> tuple[int, int, int]:
    """Rank by distinct overlap, preferring exact words and title matches on ties."""
    dataset_format = dataset.format.casefold()
    if selected_format and dataset_format != selected_format:
        return 0, 0, 0
    title = dataset.title.casefold()
    metadata = " ".join((title, (dataset.agency or "").casefold(), dataset_format))
    return (
        sum(term in metadata for term in terms),
        len(terms & _catalog_tokens(metadata)),
        sum(term in title for term in terms),
    )


def _ranked_datasets(
    matches: dict[str, tuple[tuple[int, int, int], DatasetSummary]],
) -> list[DatasetSummary]:
    """Sort a catalog batch by relevance while preserving provider order on ties."""
    ranked = sorted(matches.values(), key=lambda match: match[0], reverse=True)
    return [dataset for _, dataset in ranked]
