"""Load the static speed-camera location dataset."""

import json
import math
from functools import lru_cache
from pathlib import Path
from typing import Any

from backend.contracts import SpeedCameraLocation

SPEED_CAMERAS_FILE = (
    Path(__file__).resolve().parents[3] / "data" / "speed_camera.json"
)


def _number(value: Any) -> float | None:
    """Convert a candidate coordinate to a float.

    Args:
        value: Value to convert.

    Returns:
        The converted number, or ``None`` for invalid input.
    """
    try:
        return float(value)
    except (OverflowError, TypeError, ValueError):
        return None


def _clean_text(value: Any) -> str | None:
    """Trim a string value and reject other or empty values.

    Args:
        value: Candidate text value.

    Returns:
        Non-empty trimmed text, or ``None``.
    """
    if not isinstance(value, str):
        return None
    cleaned = value.strip()
    return cleaned or None


def _record_number(
    record: dict[str, Any],
    primary_key: str,
    fallback_key: str,
) -> float | None:
    """Read a numeric field, falling back only when the primary is absent.

    Args:
        record: Candidate camera record.
        primary_key: Preferred field name.
        fallback_key: Alternative field name.

    Returns:
        The parsed field value, or ``None`` when it is invalid or missing.
    """
    value = record.get(primary_key)
    if value is None:
        value = record.get(fallback_key)
    return _number(value)


def _coordinates(
    record: dict[str, Any],
) -> tuple[float, float] | None:
    """Read and validate a camera's geographic coordinates.

    Args:
        record: Candidate camera record.

    Returns:
        A valid latitude/longitude pair, or ``None`` if either is invalid.
    """
    latitude = _record_number(record, "latitude", "location_latitude")
    longitude = _record_number(record, "longitude", "location_longitude")
    if latitude is None or longitude is None:
        return None
    if (
        not math.isfinite(latitude)
        or not math.isfinite(longitude)
        or not -90 <= latitude <= 90
        or not -180 <= longitude <= 180
    ):
        return None
    return latitude, longitude


def _normalize_record(record: Any) -> SpeedCameraLocation | None:
    """Validate and normalize one speed-camera record.

    Args:
        record: Candidate record from a local snapshot or provider response.

    Returns:
        A normalized camera record, or ``None`` when required fields are invalid.
    """
    if not isinstance(record, dict):
        return None

    camera_type = _clean_text(
        record.get("type") or record.get("type_of_speed_camera")
    )
    location = _clean_text(record.get("location"))
    if camera_type is None or location is None:
        return None

    coordinates = _coordinates(record)
    if coordinates is None:
        return None
    latitude, longitude = coordinates

    return {
        "type": camera_type,
        "location": location,
        "latitude": latitude,
        "longitude": longitude,
    }


@lru_cache(maxsize=1)
def speed_camera_locations() -> tuple[SpeedCameraLocation, ...]:
    """Load valid speed-camera locations from the checked-in JSON snapshot.

    Returns:
        Normalized camera records, or an empty tuple when the file is absent.

    Raises:
        json.JSONDecodeError: The snapshot contains invalid JSON.

    Examples:
        >>> speed_camera_locations()
    """
    try:
        with SPEED_CAMERAS_FILE.open(encoding="utf-8") as file:
            records: Any = json.load(file)
    except OSError:
        return ()
    return normalize_speed_camera_records(records)


def normalize_speed_camera_records(
    records: Any,
) -> tuple[SpeedCameraLocation, ...]:
    """Validate camera records from a snapshot or Data.gov.sg response.

    Invalid records are skipped; a non-list input produces an empty tuple.

    Args:
        records: Candidate list of camera records.

    Returns:
        Valid normalized speed-camera records.

    Examples:
        >>> records = [{
        ...     "type": "Fixed", "location": "Example Road",
        ...     "latitude": 1.3, "longitude": 103.8,
        ... }]
        >>> normalize_speed_camera_records(records)[0]["type"]
        'Fixed'
    """
    if not isinstance(records, list):
        return ()
    locations: list[SpeedCameraLocation] = []
    for record in records:
        location = _normalize_record(record)
        if location is not None:
            locations.append(location)
    return tuple(locations)
