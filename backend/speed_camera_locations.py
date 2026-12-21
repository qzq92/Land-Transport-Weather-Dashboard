"""Load the static speed-camera location dataset."""

import json
import math
from functools import lru_cache
from pathlib import Path
from typing import Any, TypedDict

SPEED_CAMERAS_FILE = (
    Path(__file__).resolve().parents[1] / "data" / "speed_camera.json"
)


def _number(value: Any) -> float | None:
    try:
        return float(value)
    except (OverflowError, TypeError, ValueError):
        return None


class SpeedCameraLocation(TypedDict):
    """Validated speed-camera type, location, and WGS84 coordinates."""

    type: str
    location: str
    latitude: float
    longitude: float


@lru_cache(maxsize=1)
def speed_camera_locations() -> tuple[SpeedCameraLocation, ...]:
    """Load valid camera locations from the checked-in JSON snapshot."""
    try:
        with SPEED_CAMERAS_FILE.open(encoding="utf-8") as file:
            records: Any = json.load(file)
    except OSError:
        return ()
    return normalize_speed_camera_records(records)


def normalize_speed_camera_records(
    records: Any,
) -> tuple[SpeedCameraLocation, ...]:
    """Validate camera records from the snapshot or Data.gov.sg response."""
    if not isinstance(records, list):
        return ()

    locations: list[SpeedCameraLocation] = []
    for record in records:
        if not isinstance(record, dict):
            continue
        camera_type = record.get("type") or record.get("type_of_speed_camera")
        location = record.get("location")
        if not isinstance(camera_type, str) or not camera_type.strip():
            continue
        if not isinstance(location, str) or not location.strip():
            continue
        latitude_value = record.get("latitude")
        if latitude_value is None:
            latitude_value = record.get("location_latitude")
        longitude_value = record.get("longitude")
        if longitude_value is None:
            longitude_value = record.get("location_longitude")
        latitude = _number(latitude_value)
        longitude = _number(longitude_value)
        if (
            latitude is None
            or longitude is None
            or not math.isfinite(latitude)
            or not math.isfinite(longitude)
            or not -90 <= latitude <= 90
            or not -180 <= longitude <= 180
        ):
            continue
        locations.append(
            {
                "type": camera_type.strip(),
                "location": location.strip(),
                "latitude": latitude,
                "longitude": longitude,
            }
        )
    return tuple(locations)
