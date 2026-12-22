"""Normalize address-search and nearby-facility provider payloads."""

from math import asin, cos, radians, sin, sqrt
from typing import Any

from backend.features.land_transport.transit.station_locations import (
    station_location_records,
)
from backend.features.shared.presenter_utils import (
    _coordinate,
    _identifier,
    _number,
    _records,
)


def search_places(payload: Any) -> list[dict[str, Any]]:
    """Normalize geocoded OneMap results for location selection.

    Args:
        payload: OneMap response containing search-result records.

    Returns:
        Places with identifiers, labels, and valid coordinates.

    Examples:
        >>> search_places([])
        []
    """
    places: list[dict[str, Any]] = []
    for index, record in enumerate(_records(payload)):
        latitude, longitude = _coordinate(record)
        if latitude is None or longitude is None:
            continue
        address = str(record.get("ADDRESS") or record.get("address") or "").strip()
        building = str(record.get("BUILDING") or record.get("building") or "").strip()
        label = ", ".join(part for part in (building, address) if part)
        places.append(
            {
                "id": _identifier(record, f"place-{index}"),
                "label": label or "Selected location",
                "latitude": latitude,
                "longitude": longitude,
            }
        )
    return places


def _distance_m(
    latitude: float,
    longitude: float,
    other_latitude: float,
    other_longitude: float,
) -> float:
    """Calculate great-circle distance between two coordinate pairs.

    Args:
        latitude: Latitude of the first point.
        longitude: Longitude of the first point.
        other_latitude: Latitude of the second point.
        other_longitude: Longitude of the second point.

    Returns:
        Approximate distance in metres.
    """
    radius = 6_371_000.0
    delta_latitude = radians(other_latitude - latitude)
    delta_longitude = radians(other_longitude - longitude)
    value = (
        sin(delta_latitude / 2) ** 2
        + cos(radians(latitude))
        * cos(radians(other_latitude))
        * sin(delta_longitude / 2) ** 2
    )
    return 2 * radius * asin(sqrt(value))


def nearby_places(
    latitude: float,
    longitude: float,
    payloads: dict[str, Any],
    *,
    radius_m: int | None = None,
) -> dict[str, Any]:
    """Normalize nearby facilities and optional bus arrivals by distance.

    Station locations from the checked-in directory are used when no MRT records
    are supplied by the provider payloads.

    Args:
        latitude: Latitude of the search centre.
        longitude: Longitude of the search centre.
        payloads: Provider records grouped by category.
        radius_m: Optional maximum distance from the centre in metres.

    Returns:
        The centre coordinates and nearby places sorted by distance.

    Examples:
        >>> result = nearby_places(1.3, 103.8, {}, radius_m=1000)
        >>> result["centre"]
        {'latitude': 1.3, 'longitude': 103.8}
    """
    merged = dict(payloads)
    if not _records(merged.get("mrt-stations")):
        merged["mrt-stations"] = {"value": list(station_location_records())}
    places: list[dict[str, Any]] = []
    for category, payload in merged.items():
        for index, record in enumerate(_records(payload)):
            item_latitude, item_longitude = _coordinate(record)
            if item_latitude is None or item_longitude is None:
                geometry = record.get("geometry", {})
                coordinates = (
                    geometry.get("coordinates") if isinstance(geometry, dict) else None
                )
                if (
                    isinstance(coordinates, list)
                    and len(coordinates) >= 2
                    and not isinstance(coordinates[0], list)
                ):
                    item_longitude = _number(coordinates[0])
                    item_latitude = _number(coordinates[1])
            if item_latitude is None or item_longitude is None:
                continue
            properties = record.get("properties", {})
            properties = properties if isinstance(properties, dict) else {}
            name = (
                record.get("name")
                or record.get("Name")
                or record.get("Description")
                or record.get("Development")
                or properties.get("name")
                or properties.get("NAME")
                or properties.get("DESCRIPTION")
                or record.get("BUS_STOP_NM")
                or record.get("STN_NAME")
                or record.get("DESCRIPTION")
                or category.replace("-", " ").title()
            )
            distance = _number(record.get("distance", record.get("Distance")))
            if distance is None:
                distance = _distance_m(
                    latitude,
                    longitude,
                    item_latitude,
                    item_longitude,
                )
            if radius_m is not None and distance > radius_m:
                continue
            places.append(
                {
                    "id": f"{category}-{_identifier(record, str(index))}",
                    "name": str(name),
                    "latitude": item_latitude,
                    "longitude": item_longitude,
                    "category": category,
                    "detail": record.get("BusStopCode")
                    if category == "bus-stops"
                    else None,
                    "distance_m": round(distance),
                    "address": record.get("ADDRESS")
                    or record.get("address")
                    or record.get("RoadName")
                    or record.get("ROAD_NAME")
                    or record.get("road"),
                    "arrivals": record.get("arrivals", [])
                    if category == "bus-stops"
                    else None,
                }
            )
    places.sort(key=lambda item: item["distance_m"])
    return {
        "centre": {"latitude": latitude, "longitude": longitude},
        "places": places,
    }
