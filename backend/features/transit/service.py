"""Bus and rail transit provider operations."""

import asyncio
from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from math import asin, cos, radians, sin, sqrt
from typing import Any, Literal

from backend.conf.loader import CONFIG
from backend.contracts import ApiResponse
from backend.exceptions import DataSourceError
from backend.features.shared.lta_pages import paged_lta_values
from backend.features.shared.provider import ProviderService
from backend.features.transit.bus_views import (
    bus_service_view,
    bus_stop_locations,
    buses_view,
)
from backend.features.transit.presenters import crowding_view, rail_status_view

PAGINATION_SKIP_PARAM = "$skip"


class TransitService(ProviderService):
    """Bus and rail transit data, including live nearby bus arrivals."""

    async def _paged_values(
        self,
        fetch: Callable[[int], Awaitable[ApiResponse]],
        *,
        page_size: int = 500,
        max_skip: int,
    ) -> list[dict[str, Any]]:
        """Read successive pages until a page is short, empty, or capped.

        Args:
            fetch: Async function that retrieves a page for a skip offset.
            page_size: Number of records expected in a full page.
            max_skip: Maximum pagination offset to request.

        Returns:
            Dictionary records collected from the available pages.
        """
        records: list[dict[str, Any]] = []
        skip = 0
        while skip < max_skip:
            batch = range(skip, min(skip + page_size * 4, max_skip), page_size)
            pages = await asyncio.gather(*(fetch(item) for item in batch))
            finished = False
            for response in pages:
                payload = response.data if isinstance(response.data, dict) else {}
                page = payload.get("value", [])
                if not isinstance(page, list) or not page:
                    finished = True
                    break
                records.extend(item for item in page if isinstance(item, dict))
                if len(page) < page_size:
                    finished = True
                    break
            if finished:
                break
            skip = batch[-1] + page_size
        return records

    async def bus_stops(self, skip: int) -> ApiResponse:
        """Fetch one page of the LTA bus-stop directory.

        Args:
            skip: Number of records to skip before this page.

        Returns:
            The provider response for the requested page.

        Raises:
            DataSourceError: If the LTA API key is not configured.

        Examples:
            >>> page = await service.bus_stops(0)
        """
        return await self.cached_get(
            "transit:bus-stops",
            CONFIG['BUS_STOPS_URL'],
            params={PAGINATION_SKIP_PARAM: skip},
            headers=self.lta_headers(),
            ttl=86400,
        )

    async def all_bus_stops(self) -> ApiResponse:
        """Fetch the available pages of the LTA bus-stop directory.

        Returns:
            A combined response containing bus-stop records.

        Raises:
            DataSourceError: If the LTA API key is not configured.

        Examples:
            >>> stops = await service.all_bus_stops()
        """
        return await paged_lta_values(
            self.cached_get,
            self.lta_headers(),
            "transit:bus-stops",
            CONFIG['BUS_STOPS_URL'],
            ttl=86400,
            max_skip=15000,
        )

    async def nearby_bus_arrivals(
        self,
        stops_payload: Any,
        latitude: float,
        longitude: float,
        radius_m: int,
    ) -> dict[str, dict[str, Any]]:
        """Fetch live arrivals for bus stops within a search radius.

        Stops without usable coordinates are skipped. A failed arrival request
        for an individual stop does not prevent results for other stops.

        Args:
            stops_payload: Bus-stop directory response containing a ``value``
                list.
            latitude: Search center latitude.
            longitude: Search center longitude.
            radius_m: Maximum distance from the search center in meters.

        Returns:
            Arrival views keyed by bus-stop code.

        Examples:
            >>> arrivals = await service.nearby_bus_arrivals(
            ...     {"value": []}, 1.283, 103.851, 500
            ... )
            >>> arrivals
            {}
        """
        payload = stops_payload if isinstance(stops_payload, dict) else {}
        records = payload.get("value", [])
        if not isinstance(records, list):
            return {}

        def distance_m(record: dict[str, Any]) -> float | None:
            """Measure the great-circle distance from the query point.

            Args:
                record: Bus-stop record containing latitude and longitude.

            Returns:
                Distance in meters, or ``None`` if coordinates are missing or
                cannot be parsed.
            """
            try:
                other_latitude = float(record["Latitude"])
                other_longitude = float(record["Longitude"])
            except (KeyError, TypeError, ValueError):
                return None
            delta_latitude = radians(other_latitude - latitude)
            delta_longitude = radians(other_longitude - longitude)
            value = (
                sin(delta_latitude / 2) ** 2
                + cos(radians(latitude))
                * cos(radians(other_latitude))
                * sin(delta_longitude / 2) ** 2
            )
            return 2 * 6_371_000 * asin(sqrt(value))

        nearby_codes = [
            str(record["BusStopCode"])
            for record in records
            if isinstance(record, dict)
            and record.get("BusStopCode")
            and (distance := distance_m(record)) is not None
            and distance <= radius_m
        ]
        stop_index = {
            str(record["BusStopCode"]): record
            for record in records
            if isinstance(record, dict) and record.get("BusStopCode")
        }
        responses = await asyncio.gather(
            *(self.bus_arrivals(code, None) for code in nearby_codes),
            return_exceptions=True,
        )
        result: dict[str, dict[str, Any]] = {}
        for code, response in zip(nearby_codes, responses, strict=True):
            if isinstance(response, BaseException):
                continue
            result[code] = buses_view(response.data, code, stop_index)
        return result

    async def bus_stop_index(self) -> dict[str, dict[str, Any]]:
        """Load the LTA bus-stop directory indexed by stop code.

        Returns:
            Bus-stop records keyed by their ``BusStopCode``.

        Raises:
            DataSourceError: If the LTA API key is not configured.

        Examples:
            >>> stops_by_code = await service.bus_stop_index()
        """
        records = await self._paged_values(self.bus_stops, max_skip=15000)
        return {
            str(record["BusStopCode"]): record
            for record in records
            if record.get("BusStopCode")
        }

    async def bus_arrivals(
        self,
        bus_stop_code: str,
        service_no: str | None,
    ) -> ApiResponse:
        """Fetch live bus arrivals at a stop.

        Args:
            bus_stop_code: LTA bus-stop code.
            service_no: Optional bus service number filter.

        Returns:
            The provider response containing arrival estimates.

        Raises:
            DataSourceError: If the LTA API key is not configured.

        Examples:
            >>> arrivals = await service.bus_arrivals("01012", None)
        """
        params = {"BusStopCode": bus_stop_code}
        if service_no:
            params["ServiceNo"] = service_no
        return await self.cached_get(
            "transit:bus-arrivals",
            CONFIG['BUS_ARRIVAL_URL'],
            params=params,
            headers=self.lta_headers(),
            ttl=30,
        )

    async def bus_services(self, skip: int) -> ApiResponse:
        """Fetch one page of LTA bus service metadata.

        Args:
            skip: Number of records to skip before this page.

        Returns:
            The provider response for the requested page.

        Raises:
            DataSourceError: If the LTA API key is not configured.

        Examples:
            >>> services = await service.bus_services(0)
        """
        return await self.cached_get(
            "transit:bus-services",
            CONFIG['BUS_SERVICES_URL'],
            params={PAGINATION_SKIP_PARAM: skip},
            headers=self.lta_headers(),
            ttl=86400,
        )

    async def bus_routes(self, skip: int) -> ApiResponse:
        """Fetch one page of LTA bus route metadata.

        Args:
            skip: Number of records to skip before this page.

        Returns:
            The provider response for the requested page.

        Raises:
            DataSourceError: If the LTA API key is not configured.

        Examples:
            >>> routes = await service.bus_routes(0)
        """
        return await self.cached_get(
            "transit:bus-routes",
            CONFIG['BUS_ROUTES_URL'],
            params={PAGINATION_SKIP_PARAM: skip},
            headers=self.lta_headers(),
            ttl=86400,
        )

    async def bus_route_records(self, service_no: str) -> list[dict[str, Any]]:
        """Return route-stop records matching a bus service number.

        Args:
            service_no: Bus service number, compared without case sensitivity.

        Returns:
            Matching route-stop records in provider order.

        Raises:
            DataSourceError: If the LTA API key is not configured.

        Examples:
            >>> route = await service.bus_route_records("147")
        """
        wanted = service_no.upper()
        records = await self._paged_values(self.bus_routes, max_skip=30000)
        return [
            record
            for record in records
            if str(record.get("ServiceNo", "")).upper() == wanted
        ]

    async def bus_locations_view(self) -> ApiResponse:
        """Return the bus-stop directory normalized for the bus map.

        Returns:
            Provider response with normalized bus-stop locations as its data.

        Raises:
            DataSourceError: If the LTA API key is not configured.

        Examples:
            >>> locations = await service.bus_locations_view()
        """
        response = await self.bus_stops(0)
        stops = await self.bus_stop_index()
        return response.model_copy(update={"data": bus_stop_locations(stops)})

    async def bus_route_view(self, service_no: str) -> ApiResponse:
        """Build the route view with stop locations and live arrivals.

        Args:
            service_no: Bus service number to retrieve.

        Returns:
            Provider response containing the normalized route view.

        Raises:
            DataSourceError: If the LTA API key is not configured or route
                records cannot be retrieved.

        Examples:
            >>> route = await service.bus_route_view("147")
        """
        response = await self.bus_routes(0)
        stops_result, records = await asyncio.gather(
            self.bus_stop_index(),
            self.bus_route_records(service_no),
            return_exceptions=True,
        )
        if isinstance(records, BaseException):
            raise records
        stops = {} if isinstance(stops_result, BaseException) else stops_result
        route_stop_codes = sorted(
            {
                str(record.get("BusStopCode"))
                for record in records
                if record.get("BusStopCode")
            }
        )
        arrival_results = await asyncio.gather(
            *(self.bus_arrivals(code, service_no) for code in route_stop_codes),
            return_exceptions=True,
        )
        next_arrivals: dict[str, dict[str, Any]] = {}
        reported_buses: dict[str, list[dict[str, Any]]] = {}
        for code, arrival_result in zip(route_stop_codes, arrival_results, strict=True):
            if isinstance(arrival_result, BaseException):
                continue
            normalized = buses_view(arrival_result.data, code, stops)
            service_arrival = next(
                (
                    item
                    for item in normalized["arrivals"]
                    if item["service_no"].upper() == service_no.upper()
                ),
                None,
            )
            if service_arrival:
                visits = service_arrival["visits"]
                reported_buses[code] = visits
                if visits:
                    next_arrivals[code] = visits[0]
        data = bus_service_view(
            records,
            service_no,
            stops,
            next_arrivals,
            reported_buses,
        )
        return response.model_copy(update={"data": data})

    async def bus_arrivals_view(
        self,
        bus_stop_code: str,
        service_no: str | None,
    ) -> ApiResponse:
        """Return normalized live arrivals with stop details when available.

        If the stop directory cannot be loaded, the arrival response is still
        normalized without stop metadata.

        Args:
            bus_stop_code: LTA bus-stop code.
            service_no: Optional bus service number filter.

        Returns:
            Provider response containing normalized arrivals and stop details.

        Raises:
            DataSourceError: If the LTA API key is not configured for the
                arrival request.

        Examples:
            >>> view = await service.bus_arrivals_view("01012", None)
        """
        response = await self.bus_arrivals(bus_stop_code, service_no)
        try:
            stops = await self.bus_stop_index()
        except DataSourceError:
            stops = {}
        return response.model_copy(
            update={"data": buses_view(response.data, bus_stop_code, stops)}
        )

    async def rail(
        self,
        resource: Literal["status", "crowding", "forecast"],
        train_line: str | None,
    ) -> ApiResponse:
        """Fetch a cached rail status, crowding, or forecast feed.

        Args:
            resource: Rail feed to retrieve.
            train_line: Optional line filter supported by the provider.

        Returns:
            The provider response for the requested rail feed.

        Raises:
            DataSourceError: If the LTA API key is not configured.

        Examples:
            >>> status = await service.rail("status", None)
        """
        specs = {
            "status": (CONFIG['TRAIN_SERVICE_ALERTS_URL'], 120),
            "crowding": (CONFIG['PCD_REALTIME_URL'], 120),
            "forecast": (CONFIG['PCD_FORECAST_URL'], 600),
        }
        url, ttl = specs[resource]
        params = {"TrainLine": train_line} if train_line else None
        return await self.cached_get(
            f"transit:rail:{resource}",
            url,
            params=params,
            headers=self.lta_headers(),
            ttl=ttl,
        )

    async def rail_banner(self) -> ApiResponse:
        """Return normalized rail status with a current update timestamp.

        Returns:
            Provider response containing the rail-status banner.

        Raises:
            DataSourceError: If the LTA API key is not configured.

        Examples:
            >>> banner = await service.rail_banner()
        """
        response = await self.rail("status", None)
        data = rail_status_view(response.data)
        data["updated_at"] = datetime.now(tz=UTC).isoformat()
        return response.model_copy(update={"data": data})

    async def normalized_crowding(
        self,
        resource: Literal["crowding", "forecast"],
        train_line: str | None,
    ) -> ApiResponse:
        """Normalize crowding or crowding-forecast readings.

        Args:
            resource: Realtime crowding feed or forecast feed.
            train_line: Optional train line to request and attach to readings.

        Returns:
            Provider response containing normalized crowding data.

        Raises:
            DataSourceError: If the LTA API key is not configured.

        Examples:
            >>> crowding = await service.normalized_crowding("crowding", None)
        """
        response = await self.rail(resource, train_line)
        data = crowding_view(response.data)
        if train_line:
            data["readings"] = [
                {**reading, "line": train_line}
                for reading in data["readings"]
            ]
        return response.model_copy(update={"data": data})
