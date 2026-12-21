"""Road transport provider operations."""

from typing import Any, Literal

from backend.conf.loader import CONFIG
from backend.conf.settings import Settings
from backend.contracts import ApiResponse
from backend.exceptions import UpstreamError
from backend.features.shared.aggregation import collect_api_responses
from backend.features.shared.provider import ProviderService
from backend.lta_pages import paged_lta_values, secure_batch_link
from backend.presenters import cameras_view, transport_view, travel_times_view
from backend.redis.cache import JsonCache
from backend.speed_camera_locations import (
    normalize_speed_camera_records,
    speed_camera_locations,
)
from backend.upstream import UpstreamClient


class TransportService(ProviderService):
    """Road transport, taxi, carpark, and EV data."""

    def __init__(
        self,
        upstream: UpstreamClient,
        cache: JsonCache,
        settings: Settings,
    ) -> None:
        super().__init__(upstream, cache, settings)
        self.speed_camera_records = speed_camera_locations()

    async def refresh_speed_camera_records(self) -> int:
        """Replace the bundled snapshot with validated Data.gov.sg records."""
        payload = await self.upstream.get_json(
            CONFIG["SPEED_CAMERAS_DATASET_API_URL"],
            headers=self.data_gov_headers(),
        )
        if not isinstance(payload, dict) or payload.get("success") is not True:
            raise UpstreamError("Data.gov.sg speed-camera response was invalid", 502)
        result = payload.get("result")
        if not isinstance(result, dict):
            raise UpstreamError("Data.gov.sg speed-camera response was invalid", 502)
        records = result.get("records")
        if not isinstance(records, list):
            raise UpstreamError("Data.gov.sg speed-camera response was invalid", 502)

        locations = normalize_speed_camera_records(records)
        total = result.get("total")
        if (
            not locations
            or len(locations) != len(records)
            or (isinstance(total, int) and total != len(records))
        ):
            raise UpstreamError(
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
        """Return a cached road-transport resource from its configured provider."""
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
        """Return EV charging points matching a six-digit postal code."""
        return await self.cached_get(
            "transport:ev",
            CONFIG['EV_CHARGING_URL'],
            params={"PostalCode": postal_code},
            headers=self.lta_headers(),
            ttl=3600,
        )

    async def taxi_stands(self) -> ApiResponse:
        """Return the LTA taxi-stand directory."""
        return await self.cached_get(
            "transport:taxi-stands",
            CONFIG['TAXI_STANDS_URL'],
            headers=self.lta_headers(),
            ttl=86400,
        )

    async def all_carparks(self) -> ApiResponse:
        """Return every LTA carpark availability page."""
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
        """Return LTA bicycle parking within Dist km of a point."""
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
        """Return island-wide EV chargers from the LTA EVCBatch listing."""

        async def fetch() -> Any:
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
        """Return the quarterly LTA vehicular-structure GeoJSON dataset."""

        async def fetch() -> Any:
            listing = await self.upstream.get_json(
                CONFIG["VEHICULAR_STRUCTURES_POLL_DOWNLOAD_URL"],
                headers=self.data_gov_headers(),
            )
            link = secure_batch_link(listing)
            if link is None:
                raise UpstreamError("Structure dataset download link unavailable", 502)
            return await self.upstream.get_json(link, headers=self.data_gov_headers())

        return await self.cache.get_or_fetch(
            "transport:vehicular-structures",
            {"url": CONFIG["VEHICULAR_STRUCTURES_POLL_DOWNLOAD_URL"]},
            fetch,
            ttl_seconds=86_400,
            stale_seconds=7 * 86_400,
        )

    async def summary(self) -> ApiResponse:
        """Return the combined road transport view."""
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
        """Return a transport resource normalized for its dedicated UI view."""
        response = await self.resource(resource)
        if resource == "cameras":
            data = cameras_view(response.data)
        elif resource == "travel-times":
            data = travel_times_view(response.data)
        else:
            return response
        return response.model_copy(update={"data": data})
