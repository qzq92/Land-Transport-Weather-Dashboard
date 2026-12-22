"""Lookup names for LTA traffic camera IDs."""

import json
from functools import lru_cache
from pathlib import Path

CAMERA_LOCATIONS_FILE = (
    Path(__file__).resolve().parents[3] / "data" / "lta_camera_id_mapping.json"
)


@lru_cache(maxsize=1)
def camera_locations() -> dict[str, str]:
    """Load the configured mapping from camera IDs to display names.

    Returns:
        Camera identifiers mapped to cleaned location names, or an empty
        dictionary when the file is unavailable or does not contain a mapping.

    Raises:
        json.JSONDecodeError: The mapping file contains invalid JSON.

    Examples:
        >>> camera_locations().get("1001")
    """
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
