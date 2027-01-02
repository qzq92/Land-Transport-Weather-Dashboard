"""Road transport provider operations."""

import asyncio
import json
import time
from collections.abc import Awaitable, Callable
from typing import Any, Literal

from pydantic import ValidationError

from backend.conf.loader import CONFIG
from backend.conf.settings import Settings
from backend.contracts import ApiResponse, TrafficSpeedBand
from backend.exceptions import DataSourceError
from backend.features.shared.aggregation import collect_api_responses
from backend.features.shared.lta_pages import paged_lta_values, secure_batch_link
from backend.features.shared.provider import ProviderService
from backend.infra.cache.redis import JsonCache
from backend.infra.http.http_client import HttpClient

from .presenters import cameras_view, transport_view, travel_times_view
from .speed_camera_locations import (
    normalize_speed_camera_records,
    speed_camera_locations,
)

SPEED_CAMERA_RESPONSE_ERROR = "Data.gov.sg speed-camera response was invalid"
TRAFFIC_SPEED_BAND_PAGE_SIZE = 500
TRAFFIC_SPEED_BAND_MAX_RECORDS = 20_000
TRAFFIC_SPEED_BAND_MAX_PAGE_BYTES = 1_048_576
TRAFFIC_SPEED_BAND_CACHE_TTL_SECONDS = 300
TRAFFIC_SPEED_BAND_STALE_TTL_SECONDS = 900


def _segment_intersects_bounds(
    segment: TrafficSpeedBand,
    *,
    south: float,
    west: float,
    north: float,
    east: float,
) -> bool:
    """Keep a segment when its coordinate bounds overlap the viewport.

    Testing both segment endpoints against the viewport would lose roads that
    cross the visible area while both endpoints are outside it.

    Args:
        segment: Validated LTA road segment.
        south: Southern latitude edge of the viewport.
        west: Western longitude edge of the viewport.
        north: Northern latitude edge of the viewport.
        east: Eastern longitude edge of the viewport.

    Returns:
        Whether the segment's axis-aligned bounds overlap the viewport.
    """
    return (
        min(segment.start_lat, segment.end_lat) <= north
        and max(segment.start_lat, segment.end_lat) >= south
        and min(segment.start_lon, segment.end_lon) <= east
        and max(segment.start_lon, segment.end_lon) >= west
    )


class TransportService(ProviderService):
    """Road transport, taxi, carpark, and EV data."""

    def __init__(
        self,
        upstream: HttpClient,
        cache: JsonCache,
        settings: Settings,
    ) -> None:
        """Initialize transport providers and the bundled speed-camera data.

        Args:
            upstream: HTTP client used for provider requests.
            cache: Cache used to store provider responses.
            settings: Application settings containing provider credentials.

        Returns:
            None.

        Examples:
            >>> service = TransportService(upstream, cache, settings)
        """
        super().__init__(upstream, cache, settings)
        self.speed_camera_records = speed_camera_locations()
        self._traffic_speed_bands_lock = asyncio.Lock()
        self._traffic_speed_bands_snapshot: ApiResponse | None = None
        self._traffic_speed_bands_cached_at: float | None = None

    async def traffic_speed_bands(
        self,
        *,
        south: float,
        west: float,
        north: float,
        east: float,
    ) -> ApiResponse:
        """Return validated LTA speed-band segments intersecting map bounds.

        The complete LTA feed is paginated and cached separately from the
        always-loaded road summary. Only the requested viewport's segment
        geometry is returned to the frontend.

        Args:
            south: Southern latitude edge of the visible map.
            west: Western longitude edge of the visible map.
            north: Northern latitude edge of the visible map.
            east: Eastern longitude edge of the visible map.

        Returns:
            The matching segments and cache metadata.

        Raises:
            DataSourceError: If LTA credentials, feed shape, or record
                validation is unavailable or invalid.

        Examples:
            >>> result = await service.traffic_speed_bands(
            ...     south=1.30, west=103.80, north=1.34, east=103.85
            ... )
            >>> "segments" in result.data
            True
        """
        url = CONFIG["TRAFFIC_SPEED_BANDS_URL"]
        headers = self.lta_headers()

        async def fetch_page(
            namespace: str,
            page_url: str,
            *,
            params: dict[str, Any],
            headers: dict[str, str],
            ttl: int,
        ) -> ApiResponse:
            """Fetch one bounded, validated OData page.

            Args:
                namespace: Cache namespace for the provider page.
                page_url: LTA endpoint URL.
                params: OData paging parameters.
                headers: Authenticated provider request headers.
                ttl: Cache lifetime in seconds.

            Returns:
                The validated cached page response.

            Raises:
                DataSourceError: If the page shape or size exceeds safe limits.
            """
            response = await self.cached_get(
                namespace,
                page_url,
                params=params,
                headers=headers,
                ttl=ttl,
                stale_ttl=TRAFFIC_SPEED_BAND_STALE_TTL_SECONDS,
            )
            payload = response.data
            if not isinstance(payload, dict) or not isinstance(
                payload.get("value"), list
            ):
                raise DataSourceError(
                    "LTA TrafficSpeedBands response was invalid",
                    502,
                )
            page_records = payload["value"]
            if len(page_records) > TRAFFIC_SPEED_BAND_PAGE_SIZE or any(
                not isinstance(record, dict) for record in page_records
            ):
                raise DataSourceError(
                    "LTA TrafficSpeedBands page exceeded safe limits",
                    502,
                )
            try:
                page_size_bytes = len(
                    json.dumps(payload, separators=(",", ":")).encode("utf-8")
                )
            except (TypeError, ValueError) as error:
                raise DataSourceError(
                    "LTA TrafficSpeedBands response was invalid",
                    502,
                ) from error
            if page_size_bytes > TRAFFIC_SPEED_BAND_MAX_PAGE_BYTES:
                raise DataSourceError(
                    "LTA TrafficSpeedBands page exceeded safe limits",
                    502,
                )
            return response

        async def fetch_snapshot() -> list[dict[str, Any]]:
            """Fetch, page, and validate the bounded global LTA snapshot.

            Returns:
                Normalized speed-band records.

            Raises:
                DataSourceError: If the feed is malformed or exceeds record
                    limits.
            """
            response = await paged_lta_values(
                fetch_page,
                headers,
                "transport:traffic-speed-bands:pages",
                url,
                ttl=TRAFFIC_SPEED_BAND_CACHE_TTL_SECONDS,
                max_skip=TRAFFIC_SPEED_BAND_MAX_RECORDS + TRAFFIC_SPEED_BAND_PAGE_SIZE,
                page_size=TRAFFIC_SPEED_BAND_PAGE_SIZE,
            )
            raw_records = response.data.get("value")
            if (
                not isinstance(raw_records, list)
                or len(raw_records) > TRAFFIC_SPEED_BAND_MAX_RECORDS
            ):
                raise DataSourceError(
                    "LTA TrafficSpeedBands dataset exceeded safe limits",
                    502,
                )
            try:
                return [
                    TrafficSpeedBand.model_validate(record).model_dump(mode="json")
                    for record in raw_records
                ]
            except ValidationError as error:
                raise DataSourceError(
                    "LTA TrafficSpeedBands contained invalid records",
                    502,
                ) from error

        snapshot = await self._traffic_speed_bands_cached_snapshot(
            url,
            fetch_snapshot,
        )
        if (
            not isinstance(snapshot.data, list)
            or len(snapshot.data) > TRAFFIC_SPEED_BAND_MAX_RECORDS
        ):
            raise DataSourceError(
                "Cached LTA TrafficSpeedBands dataset was invalid",
                502,
            )
        try:
            segments = [
                TrafficSpeedBand.model_validate(record) for record in snapshot.data
            ]
        except ValidationError as error:
            raise DataSourceError(
                "Cached LTA TrafficSpeedBands dataset was invalid",
                502,
            ) from error
        visible_segments = [
            segment.model_dump(mode="json")
            for segment in segments
            if _segment_intersects_bounds(
                segment,
                south=south,
                west=west,
                north=north,
                east=east,
            )
        ]
        return snapshot.model_copy(update={"data": {"segments": visible_segments}})

    async def _traffic_speed_bands_cached_snapshot(
        self,
        url: str,
        fetch_snapshot: Callable[[], Awaitable[list[dict[str, Any]]]],
    ) -> ApiResponse:
        """Return the shared cached speed-band snapshot with an in-process L1.

        Args:
            url: LTA TrafficSpeedBands endpoint URL.
            fetch_snapshot: Async function that downloads and validates the
                complete snapshot.

        Returns:
            The cached complete snapshot and refreshed cache metadata.
        """
        async with self._traffic_speed_bands_lock:
            now = time.monotonic()
            cached = self._traffic_speed_bands_snapshot
            cached_at = self._traffic_speed_bands_cached_at
            if cached is not None and cached_at is not None:
                age = cached.meta.age_seconds + now - cached_at
                if age < TRAFFIC_SPEED_BAND_CACHE_TTL_SECONDS:
                    metadata = cached.meta.model_copy(
                        update={"state": "hit", "age_seconds": round(age, 3)}
                    )
                    return cached.model_copy(update={"meta": metadata})

            response = await self.cache.get_or_fetch(
                "transport:traffic-speed-bands:snapshot",
                {"url": url},
                fetch_snapshot,
                ttl_seconds=TRAFFIC_SPEED_BAND_CACHE_TTL_SECONDS,
                stale_seconds=TRAFFIC_SPEED_BAND_STALE_TTL_SECONDS,
            )
            if not response.meta.stale:
                self._traffic_speed_bands_snapshot = response
                self._traffic_speed_bands_cached_at = time.monotonic()
            return response

    async def refresh_speed_camera_records(self) -> int:
        """Replace the bundled speed-camera snapshot with validated records.

        The stored snapshot is changed only when the provider response contains
        a complete, valid dataset.

        Returns:
            Number of validated speed-camera locations stored.

        Raises:
            DataSourceError: If the provider response is invalid or incomplete.

        Examples:
            >>> count = await service.refresh_speed_camera_records()
        """
        payload = await self.upstream.get_json(
            CONFIG["SPEED_CAMERAS_DATASET_API_URL"],
            headers=self.data_gov_headers(),
        )
        if not isinstance(payload, dict) or payload.get("success") is not True:
            raise DataSourceError(
                SPEED_CAMERA_RESPONSE_ERROR,
                502,
            )
        result = payload.get("result")
        if not isinstance(result, dict):
            raise DataSourceError(
                SPEED_CAMERA_RESPONSE_ERROR,
                502,
            )
        records = result.get("records")
        if not isinstance(records, list):
            raise DataSourceError(
                SPEED_CAMERA_RESPONSE_ERROR,
                502,
            )

        locations = normalize_speed_camera_records(records)
        total = result.get("total")
        if (
            not locations
            or len(locations) != len(records)
            or (isinstance(total, int) and total != len(records))
        ):
            raise DataSourceError(
                "Data.gov.sg returned an incomplete speed-camera dataset",
                502,
            )
        self.speed_camera_records = locations
        return len(locations)

    async def resource(
        self,
        resource: Literal[
            "cameras",
            "incidents",
            "travel-times",
            "taxis",
            "carparks",
            "vms",
            "faulty-lights",
        ],
    ) -> ApiResponse:
        """Fetch a cached road-transport resource from its provider.

        Args:
            resource: Configured road-transport resource to retrieve.

        Returns:
            The cached or newly fetched provider response.

        Raises:
            DataSourceError: If the resource requires LTA credentials that are
                not configured.

        Examples:
            >>> cameras = await service.resource("cameras")
        """
        specs = {
            "cameras": (CONFIG['TRAFFIC_IMAGES_API_URL'], False, 120),
            "incidents": (CONFIG['TRAFFIC_INCIDENTS_URL'], True, 120),
            "travel-times": (CONFIG['EST_TRAVEL_TIMES_URL'], True, 120),
            "taxis": (CONFIG['TAXI_API_URL'], False, 120),
            "carparks": (CONFIG['CARPARK_AVAILABILITY_URL'], True, 120),
            "vms": (CONFIG['VMS_URL'], True, 120),
            "faulty-lights": (CONFIG['FAULTY_TRAFFIC_LIGHTS_URL'], True, 120),
        }
        url, requires_lta, ttl = specs[resource]
        headers = self.lta_headers() if requires_lta else self.data_gov_headers()
        return await self.cached_get(
            f"transport:{resource}",
            url,
            headers=headers,
            ttl=ttl,
        )

    async def ev_chargers(self, postal_code: str) -> ApiResponse:
        """Fetch EV charging points for a postal code.

        Args:
            postal_code: Postal code used to filter charging points.

        Returns:
            Provider response containing matching EV charging points.

        Raises:
            DataSourceError: If the LTA API key is not configured.

        Examples:
            >>> chargers = await service.ev_chargers("018956")
        """
        return await self.cached_get(
            "transport:ev",
            CONFIG['EV_CHARGING_URL'],
            params={"PostalCode": postal_code},
            headers=self.lta_headers(),
            ttl=3600,
        )

    async def taxi_stands(self) -> ApiResponse:
        """Fetch the LTA taxi-stand directory.

        Returns:
            Cached or newly fetched taxi-stand records.

        Raises:
            DataSourceError: If the LTA API key is not configured.

        Examples:
            >>> stands = await service.taxi_stands()
        """
        return await self.cached_get(
            "transport:taxi-stands",
            CONFIG['TAXI_STANDS_URL'],
            headers=self.lta_headers(),
            ttl=86400,
        )

    async def all_carparks(self) -> ApiResponse:
        """Fetch and combine the available LTA carpark pages.

        Returns:
            Combined carpark availability response.

        Raises:
            DataSourceError: If the LTA API key is not configured.

        Examples:
            >>> carparks = await service.all_carparks()
        """
        return await paged_lta_values(
            self.cached_get,
            self.lta_headers(),
            "transport:carparks",
            CONFIG['CARPARK_AVAILABILITY_URL'],
            ttl=120,
            max_skip=5000,
        )

    async def bicycle_parking(
        self,
        latitude: float,
        longitude: float,
        radius_m: int,
    ) -> ApiResponse:
        """Fetch LTA bicycle parking around a geographic point.

        The radius is converted from meters to the provider's ``Dist`` value
        in kilometers, with a minimum request distance of 0.1 km.

        Args:
            latitude: Search center latitude.
            longitude: Search center longitude.
            radius_m: Search radius in meters.

        Returns:
            Provider response containing nearby bicycle parking.

        Raises:
            DataSourceError: If the LTA API key is not configured.

        Examples:
            >>> parking = await service.bicycle_parking(1.283, 103.851, 500)
        """
        return await self.cached_get(
            "transport:bicycle-parking",
            CONFIG['BICYCLE_PARKING_URL'],
            params={
                "Lat": latitude,
                "Long": longitude,
                "Dist": max(radius_m / 1000.0, 0.1),
            },
            headers=self.lta_headers(),
            ttl=600,
        )

    async def ev_chargers_batch(self) -> ApiResponse:
        """Fetch the island-wide EV-charger batch dataset.

        Returns:
            Cached or newly fetched EV-charger dataset.

        Raises:
            DataSourceError: If the LTA API key is not configured.

        Examples:
            >>> chargers = await service.ev_chargers_batch()
        """

        async def fetch() -> Any:
            """Resolve and download the batch file when the listing provides it.

            Returns:
                The batch dataset, or the original listing if it has no file
                link.
            """
            listing = await self.upstream.get_json(
                CONFIG['EV_CHARGING_BATCH_URL'],
                headers=self.lta_headers(),
            )
            link = secure_batch_link(listing)
            if link is None:
                return listing
            return await self.upstream.get_json(link)

        return await self.cache.get_or_fetch(
            "transport:ev-chargers",
            {"url": CONFIG['EV_CHARGING_BATCH_URL'], "representation": "file"},
            fetch,
            ttl_seconds=3600,
            stale_seconds=86400,
        )

    async def vehicular_structures(self) -> ApiResponse:
        """Fetch the quarterly LTA vehicular-structure GeoJSON dataset.

        Returns:
            Cached or newly fetched structure dataset.

        Raises:
            DataSourceError: If the listing has no secure download link.

        Examples:
            >>> structures = await service.vehicular_structures()
        """

        async def fetch() -> Any:
            """Resolve and download the structure dataset from its listing.

            Returns:
                Downloaded GeoJSON payload.

            Raises:
                DataSourceError: If the listing has no secure download link.
            """
            listing = await self.upstream.get_json(
                CONFIG["VEHICULAR_STRUCTURES_POLL_DOWNLOAD_URL"],
                headers=self.data_gov_headers(),
            )
            link = secure_batch_link(listing)
            if link is None:
                raise DataSourceError(
                    "Structure dataset download link unavailable",
                    502,
                )
            return await self.upstream.get_json(link, headers=self.data_gov_headers())

        return await self.cache.get_or_fetch(
            "transport:vehicular-structures",
            {"url": CONFIG["VEHICULAR_STRUCTURES_POLL_DOWNLOAD_URL"]},
            fetch,
            ttl_seconds=86_400,
            stale_seconds=7 * 86_400,
        )

    async def summary(self) -> ApiResponse:
        """Combine road, parking, and structure data for the transport view.

        Provider failures are reflected in response metadata while successfully
        fetched resources remain available.

        Returns:
            Normalized transport summary and provider metadata.

        Examples:
            >>> summary = await service.summary()
            >>> "metrics" in summary.data
            True
        """
        resources = (
            "taxis",
            "incidents",
            "carparks",
            "cameras",
            "vms",
            "faulty-lights",
        )
        payloads, metadata = await collect_api_responses(
            {
                resource: lambda value=resource: self.resource(value)
                for resource in resources
            }
            | {"structures": self.vehicular_structures}
        )
        payloads["speed_cameras"] = {"value": list(self.speed_camera_records)}
        return ApiResponse(data=transport_view(payloads), meta=metadata)

    async def presented_resource(
        self,
        resource: Literal[
            "cameras",
            "incidents",
            "travel-times",
            "taxis",
            "carparks",
            "vms",
            "faulty-lights",
        ],
    ) -> ApiResponse:
        """Normalize a resource for its dedicated transport view when needed.

        Args:
            resource: Transport resource to retrieve and present.

        Returns:
            Provider response, normalized for camera and travel-time resources.

        Raises:
            DataSourceError: If the resource requires unavailable LTA
                credentials.

        Examples:
            >>> view = await service.presented_resource("cameras")
        """
        response = await self.resource(resource)
        if resource == "cameras":
            data = cameras_view(response.data)
        elif resource == "travel-times":
            data = travel_times_view(response.data)
        else:
            return response
        return response.model_copy(update={"data": data})
