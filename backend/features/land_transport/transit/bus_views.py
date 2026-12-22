"""Bus arrival, stop, and route view models."""

from datetime import UTC, datetime
from math import isfinite
from typing import Any


def _number(value: Any) -> float | None:
    """Convert a provider value to a float when possible.

    Args:
        value: Value to convert.

    Returns:
        The converted number, or ``None`` for invalid input.
    """
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _text(value: object) -> str | None:
    """Convert a populated provider value to text.

    Args:
        value: Value to convert.

    Returns:
        Its string representation, or ``None`` for an empty value.
    """
    if value is None or value == "":
        return None
    return str(value)


def _bus_position(bus: dict[str, Any]) -> tuple[float | None, float | None]:
    """Read a valid, non-zero bus position from an LTA arrival record.

    Args:
        bus: One bus arrival record.

    Returns:
        Latitude and longitude, or ``(None, None)`` for invalid coordinates.
    """
    latitude = _number(bus.get("Latitude"))
    longitude = _number(bus.get("Longitude"))
    if (
        latitude is None
        or longitude is None
        or not isfinite(latitude)
        or not isfinite(longitude)
        or not -90 <= latitude <= 90
        or not -180 <= longitude <= 180
        or (latitude == 0 and longitude == 0)
    ):
        return None, None
    return latitude, longitude


def _bus_stop_record(stops: dict[str, Any], code: object) -> dict[str, Any]:
    """Look up a bus-stop record and reject non-dictionary entries.

    Args:
        stops: Stop directory keyed by stop code.
        code: Code used to select a stop.

    Returns:
        The matching stop record, or an empty dictionary.
    """
    record = stops.get(str(code), {})
    return record if isinstance(record, dict) else {}


def _bus_visit(bus: dict[str, Any], now: datetime) -> dict[str, Any]:
    """Normalize one of the next three buses for a service.

    Args:
        bus: LTA arrival data for one bus.
        now: Reference time used to calculate minutes until arrival.

    Returns:
        Arrival minutes, load, accessibility, vehicle type, and coordinates.
    """
    estimated = bus.get("EstimatedArrival")
    minutes = None
    if estimated:
        try:
            arrival = datetime.fromisoformat(str(estimated))
            minutes = max(0, round((arrival - now).total_seconds() / 60))
        except ValueError:
            minutes = None
    load_code = str(bus.get("Load", ""))
    latitude, longitude = _bus_position(bus)
    return {
        "minutes": minutes,
        "load": {
            "SEA": "seats",
            "SDA": "standing",
            "LSD": "limited",
        }.get(load_code, "unknown"),
        "wheelchair": str(bus.get("Feature", "")) == "WAB",
        "type": bus.get("Type"),
        "latitude": latitude,
        "longitude": longitude,
    }


def buses_view(
    payload: Any,
    stop_code: str,
    stops: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Normalize an LTA BusArrival response into one row per service.

    Args:
        payload: Provider response containing a ``Services`` list.
        stop_code: Bus-stop code associated with the response.
        stops: Optional stop directory used for stop names and destinations.

    Returns:
        Stop details and each service's next three bus arrivals.

    Examples:
        >>> buses_view({"Services": []}, "12345", {})["arrivals"]
        []
    """
    directory = stops or {}
    services = payload.get("Services", []) if isinstance(payload, dict) else []
    arrivals: list[dict[str, Any]] = []
    now = datetime.now(UTC)
    for service in services:
        if not isinstance(service, dict):
            continue
        visits: list[dict[str, Any]] = []
        destination_code = None
        for bus_key in ("NextBus", "NextBus2", "NextBus3"):
            bus = service.get(bus_key)
            if not isinstance(bus, dict):
                visits.append(
                    {
                        "minutes": None,
                        "load": "unknown",
                        "wheelchair": False,
                        "type": None,
                        "latitude": None,
                        "longitude": None,
                    }
                )
                continue
            destination_code = destination_code or bus.get("DestinationCode")
            visits.append(_bus_visit(bus, now))
        destination = _bus_stop_record(directory, destination_code)
        arrivals.append(
            {
                "service_no": str(service.get("ServiceNo", "")),
                "operator": _text(service.get("Operator")),
                "destination": _text(destination.get("Description"))
                or _text(destination_code),
                "visits": visits,
            }
        )
    current = _bus_stop_record(directory, stop_code)
    return {
        "stop": {
            "code": stop_code,
            "name": _text(current.get("Description")) or f"Bus stop {stop_code}",
            "road": _text(current.get("RoadName")),
            "latitude": _number(current.get("Latitude")),
            "longitude": _number(current.get("Longitude")),
        },
        "arrivals": arrivals,
    }


def bus_stop_locations(stops: dict[str, Any]) -> dict[str, Any]:
    """Return bus stops with usable coordinates for the arrivals map.

    Args:
        stops: Stop directory keyed by bus-stop code.

    Returns:
        A mapping containing normalized stop locations.

    Examples:
        >>> bus_stop_locations({})
        {'stops': []}
    """
    locations: list[dict[str, Any]] = []
    for code, record in stops.items():
        if not isinstance(record, dict):
            continue
        latitude = _number(record.get("Latitude"))
        longitude = _number(record.get("Longitude"))
        if latitude is None or longitude is None:
            continue
        locations.append(
            {
                "code": str(code),
                "name": _text(record.get("Description")) or str(code),
                "road": _text(record.get("RoadName")),
                "latitude": latitude,
                "longitude": longitude,
            }
        )
    return {"stops": locations}


def _route_stop(
    row: dict[str, Any],
    directory: dict[str, Any],
    next_arrivals: dict[str, dict[str, Any]],
    reported_buses: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    """Normalize one stop within an ordered bus-service direction.

    Args:
        row: LTA route-stop record.
        directory: Stop directory used to resolve display names and coordinates.
        next_arrivals: Next-arrival data keyed by stop code.
        reported_buses: Reported bus positions keyed by stop code.

    Returns:
        A stop record with sequence, location, arrival, and bus details.
    """
    code = str(row.get("BusStopCode") or "")
    info = _bus_stop_record(directory, code)
    next_arrival = next_arrivals.get(code)
    return {
        "code": code,
        "name": _text(info.get("Description")) or code,
        "sequence": int(_number(row.get("StopSequence")) or 0),
        "latitude": _number(info.get("Latitude")),
        "longitude": _number(info.get("Longitude")),
        "next_arrival_minutes": (
            next_arrival.get("minutes") if next_arrival else None
        ),
        "next_arrival": next_arrival,
        "reported_buses": reported_buses.get(code, []),
    }


def bus_service_view(
    records: list[dict[str, Any]],
    service_no: str,
    stops: dict[str, Any] | None = None,
    next_arrivals: dict[str, dict[str, Any]] | None = None,
    reported_buses: dict[str, list[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Group one bus service's route stops by direction.

    Args:
        records: Route-stop records for the service.
        service_no: Bus service number used in the response.
        stops: Optional stop directory for names and coordinates.
        next_arrivals: Optional next-arrival data keyed by stop code.
        reported_buses: Optional reported bus positions keyed by stop code.

    Returns:
        The service number and directions with ordered stops.

    Examples:
        >>> bus_service_view([], "10")
        {'service_no': '10', 'directions': []}
    """
    directory = stops or {}
    arrivals = next_arrivals or {}
    bus_positions = reported_buses or {}
    grouped: dict[str, list[dict[str, Any]]] = {}
    for record in records:
        direction = str(record.get("Direction") or "1")
        grouped.setdefault(direction, []).append(record)
    directions: list[dict[str, Any]] = []
    for direction, rows in sorted(grouped.items()):
        ordered = sorted(
            rows,
            key=lambda row: int(_number(row.get("StopSequence")) or 0),
        )
        route_stops: list[dict[str, Any]] = []
        for row in ordered:
            route_stops.append(
                _route_stop(row, directory, arrivals, bus_positions)
            )
        first = ordered[0] if ordered else {}
        directions.append(
            {
                "direction": direction,
                "origin": route_stops[0]["name"] if route_stops else "",
                "destination": route_stops[-1]["name"] if route_stops else "",
                "operator": _text(first.get("Operator")),
                "first_bus": _text(first.get("WD_FirstBus")),
                "last_bus": _text(first.get("WD_LastBus")),
                "stops": route_stops,
            }
        )
    return {"service_no": service_no, "directions": directions}
