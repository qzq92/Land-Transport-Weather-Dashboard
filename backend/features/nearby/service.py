"""Application services for nearby search and facility aggregation."""

from typing import Any

from backend.contracts import ApiResponse
from backend.features.land_transport.road.service import TransportService
from backend.features.land_transport.transit.service import TransitService
from backend.features.locations.service import LocationService
from backend.features.nearby.presenters import nearby_places, search_places
from backend.features.shared.aggregation import collect_api_responses


class NearbyService:
    """Compose location, transport, and transit data for the Nearby UI."""

    def __init__(
        self,
        locations: LocationService,
        transit: TransitService,
        transport: TransportService,
    ) -> None:
        """Store the providers that supply nearby-place data.

        Args:
            locations: Service for address searches and amenity datasets.
            transit: Service for bus-stop and live-arrival data.
            transport: Service for road and parking facilities.

        Returns:
            None.

        Examples:
            >>> service = NearbyService(locations, transit, transport)
        """
        self.locations = locations
        self.transit = transit
        self.transport = transport

    async def search(self, query: str) -> ApiResponse:
        """Search for an address and normalize it for the Nearby UI.

        Args:
            query: Address or place text to search for.

        Returns:
            Address results in the Nearby feature's response representation.

        Raises:
            DataSourceError: If OneMap credentials are unavailable or token
                retrieval fails.

        Examples:
            >>> results = await service.search("Marina Bay")
        """
        response = await self.locations.search(query, 1, True)
        return response.model_copy(update={"data": search_places(response.data)})

    async def nearby(
        self,
        latitude: float,
        longitude: float,
        radius_m: int,
    ) -> ApiResponse:
        """Aggregate nearby facilities and attach live bus arrivals.

        Provider failures are reported through response metadata while
        available facility data is retained.

        Args:
            latitude: Search center latitude.
            longitude: Search center longitude.
            radius_m: Search radius in meters.

        Returns:
            Nearby facilities, bus arrivals, and provider metadata.

        Examples:
            >>> places = await service.nearby(1.283, 103.851, 500)
        """
        payloads, metadata = await collect_api_responses(
            {
                "bus-stops": self.transit.all_bus_stops,
                "taxi-stands": self.transport.taxi_stands,
                "carparks": self.transport.all_carparks,
                "bicycle-parking": lambda: self.transport.bicycle_parking(
                    latitude, longitude, radius_m
                ),
                "ev-charging": self.transport.ev_chargers_batch,
                "parks": lambda: self.locations.amenity("parks"),
                "sports-fields": lambda: self.locations.amenity("sports-fields"),
                "recycling-bins": lambda: self.locations.amenity("recycling-bins"),
                "hawker-centres": lambda: self.locations.amenity("hawker-centres"),
            }
        )
        arrivals = await self.transit.nearby_bus_arrivals(
            payloads.get("bus-stops"),
            latitude,
            longitude,
            radius_m,
        )
        bus_stops = payloads.get("bus-stops")
        if isinstance(bus_stops, dict):
            records = bus_stops.get("value")
            for record in records if isinstance(records, list) else []:
                if isinstance(record, dict):
                    stop_arrivals = arrivals.get(str(record.get("BusStopCode")))
                    if stop_arrivals is not None:
                        record["arrivals"] = stop_arrivals.get("arrivals", [])

        data: dict[str, Any] = nearby_places(
            latitude,
            longitude,
            payloads,
            radius_m=radius_m,
        )
        return ApiResponse(data=data, meta=metadata)
