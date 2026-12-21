"""Healthcare wait-time provider operations."""

import asyncio
from typing import Any, ClassVar

from backend.conf.loader import CONFIG
from backend.contracts import ApiResponse
from backend.exceptions import UpstreamError
from backend.features.shared.provider import ProviderService
from backend.healthcare import healthcare_view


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
        """Fetch, parse, and cache the official hospital wait pages."""

        async def fetch() -> dict[str, Any]:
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
                raise UpstreamError(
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
