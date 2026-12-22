"""Environmental index and disease-cluster provider operations."""

from typing import Any, Literal

from backend.conf.loader import CONFIG
from backend.contracts import ApiResponse
from backend.exceptions import DataSourceError
from backend.features.environment.presenters import (
    environment_view,
    health_clusters_view,
)
from backend.features.shared.aggregation import collect_api_responses
from backend.features.shared.provider import ProviderService


class EnvironmentService(ProviderService):
    """Environmental indices and disease clusters."""

    async def index(
        self,
        metric: Literal["psi", "uv", "wbgt"],
    ) -> ApiResponse:
        """Fetch a cached environmental index.

        Args:
            metric: Index to retrieve: PSI, UV, or WBGT.

        Returns:
            The provider response for the requested index.

        Examples:
            >>> response = await service.index("psi")
        """
        url = {"psi": CONFIG['PSI_URL'], "uv": CONFIG['UV_URL'], "wbgt": CONFIG['WBGT_URL']}[metric]
        return await self.cached_get(
            f"environment:{metric}",
            url,
            headers=self.data_gov_headers(),
            ttl=120,
        )

    async def clusters(
        self,
        disease: Literal["dengue", "zika"],
    ) -> ApiResponse:
        """Resolve and cache disease-cluster data from its download listing.

        The polling endpoint supplies a temporary download URL, which is
        validated as HTTPS before the dataset is fetched.

        Args:
            disease: Disease dataset to retrieve.

        Returns:
            The cached or newly downloaded cluster response.

        Raises:
            DataSourceError: If the polling endpoint does not provide a secure
                download URL.

        Examples:
            >>> response = await service.clusters("dengue")
        """
        poll_url = {
            "dengue": CONFIG['DENGUE_POLL_DOWNLOAD_URL'],
            "zika": CONFIG['ZIKA_POLL_DOWNLOAD_URL'],
        }[disease]

        async def fetch() -> Any:
            """Resolve the secure dataset URL and retrieve its JSON payload.

            Returns:
                The downloaded cluster dataset.

            Raises:
                DataSourceError: If the polling response has no HTTPS URL.
            """
            poll = await self.upstream.get_json(
                poll_url,
                headers=self.data_gov_headers(),
            )
            download_url = None
            if isinstance(poll, dict):
                download_url = poll.get("url")
                if not download_url and isinstance(poll.get("data"), dict):
                    download_url = poll["data"].get("url")
            if not isinstance(download_url, str) or not download_url.startswith(
                "https://"
            ):
                raise DataSourceError(
                    "Cluster provider did not return a secure download URL",
                    502,
                )
            return await self.upstream.get_json(download_url)

        return await self.cache.get_or_fetch(
            f"environment:clusters:{disease}",
            {"poll_url": poll_url},
            fetch,
            ttl_seconds=86400,
            stale_seconds=604800,
        )

    async def summary(self) -> ApiResponse:
        """Combine environmental indices with dengue and Zika clusters.

        Returns:
            Normalized environmental data, cluster summaries, and provider
            metadata.

        Examples:
            >>> summary = await service.summary()
            >>> "clusters" in summary.data
            True
        """
        metrics = ("psi", "uv", "wbgt")
        payloads, metadata = await collect_api_responses(
            {
                "psi": lambda: self.index("psi"),
                "uv": lambda: self.index("uv"),
                "wbgt": lambda: self.index("wbgt"),
                "dengue": lambda: self.clusters("dengue"),
                "zika": lambda: self.clusters("zika"),
            }
        )
        data = environment_view(
            {metric: payloads.get(metric, {}) for metric in metrics}
        )
        data["clusters"] = health_clusters_view(
            {
                disease: payloads.get(disease, {})
                for disease in ("dengue", "zika")
            }
        )
        return ApiResponse(data=data, meta=metadata)
