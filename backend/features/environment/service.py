"""Environmental index and disease-cluster provider operations."""

from typing import Any, Literal

from backend.conf.loader import CONFIG
from backend.contracts import ApiResponse
from backend.exceptions import UpstreamError
from backend.features.shared.aggregation import collect_api_responses
from backend.features.shared.provider import ProviderService
from backend.presenters import environment_view, health_clusters_view


class EnvironmentService(ProviderService):
    """Environmental indices and disease clusters."""

    async def index(
        self,
        metric: Literal["psi", "uv", "wbgt"],
    ) -> ApiResponse:
        """Return a cached PSI, UV, or WBGT environmental index."""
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
        """Download and cache dengue or Zika cluster data."""
        poll_url = {
            "dengue": CONFIG['DENGUE_POLL_DOWNLOAD_URL'],
            "zika": CONFIG['ZIKA_POLL_DOWNLOAD_URL'],
        }[disease]

        async def fetch() -> Any:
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
                raise UpstreamError(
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
        """Return the combined environmental indices and disease clusters."""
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
