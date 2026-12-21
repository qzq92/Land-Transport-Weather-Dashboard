"""Application services for nearby search and facility aggregation."""

from typing import Any

from backend.contracts import ApiResponse
from backend.features.locations.service import LocationService
from backend.features.shared.aggregation import collect_api_responses
from backend.features.transit.service import TransitService
from backend.features.transport.service import TransportService
from backend.presenters import nearby_places, search_places


class NearbyService:
    """Compose location, transport, and transit data for the Nearby UI."""

    def __init__(
        self,
        locations: LocationService,
        transit: TransitService,
        transport: TransportService,
    ) -> None:
        self.locations = locations
        self.transit = transit
        self.transport = transport

    async def search(self, query: str) -> ApiResponse:
        """Return address-search results in the Nearby UI representation."""
        response = await self.locations.search(query, 1, True)
        return response.model_copy(update={"data": search_places(response.data)})

    async def nearby(
        self,
        latitude: float,
        longitude: float,
        radius_m: int,
    ) -> ApiResponse:
        """Aggregate nearby facilities and attach live bus arrivals."""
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
