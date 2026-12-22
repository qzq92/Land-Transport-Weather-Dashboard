"""Healthcare wait-time provider operations."""

import asyncio
from typing import Any, ClassVar

from backend.conf.loader import CONFIG
from backend.contracts import ApiResponse
from backend.exceptions import DataSourceError
from backend.features.healthcare.presenters import healthcare_view
from backend.features.shared.provider import ProviderService


class HealthcareService(ProviderService):
    """Official hospital emergency queue pages."""

    PAGE_HEADERS: ClassVar[dict[str, str]] = {
        "Accept": "text/html,application/xhtml+xml;q=0.9,*/*;q=0.8",
        "Accept-Language": "en-SG,en;q=0.9",
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/122.0.0.0 Safari/537.36"
        ),
    }
    SOURCES: ClassVar[dict[str, dict[str, str]]] = {
        "ttsh": {
            "name": "Tan Tock Seng Hospital",
            "url": CONFIG['TTSH_EMERGENCY_WAIT_URL'],
        },
        "woodlands": {
            "name": "Woodlands Health",
            "url": CONFIG['WOODLANDS_EMERGENCY_WAIT_URL'],
        },
        "ktph": {
            "name": "Khoo Teck Puat Hospital",
            "url": CONFIG['KTPH_EMERGENCY_WAIT_URL'],
        },
        "nuhs": {
            "name": "NUHS hospitals",
            "url": CONFIG['NUHS_EMERGENCY_WAIT_URL'],
        },
    }

    async def wait_times(self) -> ApiResponse:
        """Fetch and normalize official hospital emergency queue pages.

        Individual hospital failures are included in the partial result when
        at least one source can be parsed.

        Returns:
            Facility wait-time data and cache metadata.

        Raises:
            DataSourceError: If every source fails and no facilities can be
                returned.

        Examples:
            >>> response = await service.wait_times()
            >>> "facilities" in response.data
            True
        """

        async def fetch() -> dict[str, Any]:
            """Load and parse all configured hospital pages.

            Returns:
                Normalized facility data, including any per-source errors.

            Raises:
                DataSourceError: If no facility data is available and all
                    configured sources failed.
            """
            results = await asyncio.gather(
                *(
                    self.cached_text(
                        f"healthcare:wait-times:{source}",
                        details["url"],
                        ttl=1_800,
                        stale_ttl=86_400,
                        headers=self.PAGE_HEADERS,
                    )
                    for source, details in self.SOURCES.items()
                ),
                return_exceptions=True,
            )
            pages: dict[str, str] = {}
            errors: dict[str, str] = {}
            for source, result in zip(self.SOURCES, results, strict=True):
                if isinstance(result, BaseException):
                    errors[source] = str(result)
                elif isinstance(result.data, str):
                    pages[source] = result.data
                else:
                    errors[source] = "Provider returned a non-text page"
            view = healthcare_view(pages, self.SOURCES, errors)
            if not view["facilities"] and errors:
                raise DataSourceError(
                    "Hospital waiting-time sources are unavailable",
                    503,
                )
            return view

        return await self.cache.get_or_fetch(
            "healthcare:wait-times",
            {"sources": self.SOURCES, "parser": "last-updated-datetime-v1"},
            fetch,
            ttl_seconds=1_800,
            stale_seconds=86_400,
        )
