"""Shared payload-normalization helpers for feature presenters."""

from typing import Any


def _records(payload: Any) -> list[dict[str, Any]]:
    """Find dictionary records in a common provider payload shape.

    Args:
        payload: Provider data, possibly wrapped in a standard collection key.

    Returns:
        Dictionary records from the first recognized list, or an empty list.
    """
    if isinstance(payload, list):
        return [item for item in payload if isinstance(item, dict)]
    if not isinstance(payload, dict):
        return []
    for key in ("value", "results", "items", "features"):
        value = payload.get(key)
        if isinstance(value, list):
            return [item for item in value if isinstance(item, dict)]
    data = payload.get("data")
    if isinstance(data, list):
        return [item for item in data if isinstance(item, dict)]
    if isinstance(data, dict):
        return _records(data)
    return []


def _number(value: Any) -> float | None:
    """Convert a provider value to a float when possible.

    Args:
        value: Value to convert.

    Returns:
        The converted number, or ``None`` for invalid numeric input.
    """
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _location_pair(value: Any) -> tuple[float | None, float | None]:
    """Parse an LTA ``lat lon`` or ``lat,lon`` coordinate string.

    Args:
        value: Coordinate string supplied by an LTA record.

    Returns:
        Parsed latitude and longitude, using ``None`` for invalid components.
    """
    if not isinstance(value, str):
        return None, None
    parts = value.replace(",", " ").split()
    if len(parts) < 2:
        return None, None
    return _number(parts[0]), _number(parts[1])


def _coordinate(
    record: dict[str, Any],
) -> tuple[float | None, float | None]:
    """Read coordinates from common provider field names.

    Args:
        record: Provider record or nested location object.

    Returns:
        Latitude and longitude, or ``None`` for either missing component.
    """
    location = record.get("location")
    source = location if isinstance(location, dict) else record
    latitude = _number(
        source.get(
            "latitude",
            source.get("Latitude", source.get("LATITUDE", source.get("lat"))),
        )
    )
    longitude = _number(
        source.get(
            "longitude",
            source.get(
                "Longitude",
                source.get(
                    "LONGITUDE",
                    source.get("lon", source.get("longtitude")),
                ),
            ),
        )
    )
    if latitude is None or longitude is None:
        latitude, longitude = _location_pair(
            source.get("Location") or source.get("location")
        )
    return latitude, longitude


def _identifier(record: dict[str, Any], fallback: str) -> str:
    """Choose the first recognized identifier or a supplied fallback.

    Args:
        record: Provider record to inspect.
        fallback: Identifier returned when no known field is populated.

    Returns:
        The selected identifier as a string.
    """
    for key in (
        "id",
        "stationId",
        "BusStopCode",
        "TaxiCode",
        "CarParkID",
        "locationId",
        "STN_NO",
        "CameraID",
        "IncidentID",
        "Name",
    ):
        value = record.get(key)
        if value not in (None, ""):
            return str(value)
    return fallback


def _first_text(record: dict[str, Any], *keys: str) -> str | None:
    """Return the first non-empty value among the requested fields.

    Args:
        record: Provider record to inspect.
        *keys: Field names checked in order.

    Returns:
        The first populated field converted to text, or ``None``.
    """
    for key in keys:
        value = record.get(key)
        if value not in (None, ""):
            return str(value)
    return None
