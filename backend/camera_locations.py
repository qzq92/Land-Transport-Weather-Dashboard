"""Lookup names for LTA traffic camera IDs."""

import json
from functools import lru_cache
from pathlib import Path

CAMERA_LOCATIONS_FILE = (
    Path(__file__).resolve().parents[1] / "data" / "lta_camera_id_mapping.json"
)


@lru_cache(maxsize=1)
def camera_locations() -> dict[str, str]:
    """Load the configured camera-ID-to-display-name mapping."""
    try:
        with CAMERA_LOCATIONS_FILE.open(encoding="utf-8") as file:
            mapping = json.load(file)
            if not isinstance(mapping, dict):
                return {}
            return {
                camera_id.strip(): location.strip()
                for camera_id, location in mapping.items()
                if isinstance(camera_id, str)
                and camera_id.strip()
                and isinstance(location, str)
                and location.strip()
            }
    except OSError:
        return {}
