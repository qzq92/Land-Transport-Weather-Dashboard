"""Transport-domain data contracts."""

from typing import TypedDict


class SpeedCameraLocation(TypedDict):
    """Validated speed-camera type, location, and WGS84 coordinates."""

    type: str
    location: str
    latitude: float
    longitude: float
