"""Lookup names and coordinates for MRT/LRT station codes."""

import json
from functools import lru_cache
from pathlib import Path
from typing import Any

STATIONS_FILE = Path(__file__).resolve().parents[3] / "data" / "MRTLRTStations.json"

# Circle Line Extension codes share stations with Circle Line.
STATION_CODE_ALIASES = {
    "CE1": "CC34",
    "CE2": "CC33",
}


@lru_cache(maxsize=1)
def station_names() -> dict[str, str]:
    """Load official names indexed by MRT/LRT station code.

    Interchange codes and Circle Line Extension aliases are included.

    Returns:
        Station codes mapped to official display names.

    Examples:
        >>> station_names().get("EW24")
    """
    names: dict[str, str] = {}
    for row in _station_rows():
        name = (row.get("STN_NAME") or "").strip()
        codes = (row.get("STN_NO") or "").strip()
        if not name or not codes:
            continue
        for code in codes.split("/"):
            normalized = code.strip().upper()
            if normalized:
                names[normalized] = name

    for alias, canonical in STATION_CODE_ALIASES.items():
        if canonical in names:
            names[alias] = names[canonical]
    return names


@lru_cache(maxsize=1)
def _station_rows() -> tuple[dict[str, Any], ...]:
    """Load dictionary rows from the checked-in station dataset.

    Returns:
        The valid station rows, or an empty tuple when the file is unavailable
        or invalid.
    """
    try:
        with STATIONS_FILE.open(encoding="utf-8") as file:
            rows = json.load(file)
    except (OSError, json.JSONDecodeError):
        return ()
    if not isinstance(rows, list):
        return ()
    return tuple(row for row in rows if isinstance(row, dict))


def station_name_for(code: str) -> str:
    """Return the official station name for a station code.

    Args:
        code: MRT/LRT station code, matched without regard to case.

    Returns:
        The official name, or an empty string when the code is unknown.

    Examples:
        >>> station_name_for("EW24")
    """
    return station_names().get(code.strip().upper(), "")


def _coordinate_number(value: Any) -> float | None:
    """Convert a station coordinate value to a float.

    Args:
        value: Candidate coordinate value from the station dataset.

    Returns:
        The numeric coordinate, or ``None`` for invalid input.
    """
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


@lru_cache(maxsize=1)
def station_location_records() -> tuple[dict[str, Any], ...]:
    """Load MRT/LRT station names and WGS84 coordinates from station data.

    Returns:
        Valid station records with a primary code, name, latitude, and longitude.

    Examples:
        >>> station_location_records()
    """
    records: list[dict[str, Any]] = []
    for row in _station_rows():
        name = (row.get("STN_NAME") or "").strip()
        codes = (row.get("STN_NO") or "").strip()
        latitude = _coordinate_number(row.get("Latitude"))
        longitude = _coordinate_number(row.get("Longitude"))
        if not name or not codes or latitude is None or longitude is None:
            continue
        records.append(
            {
                "STN_NAME": name,
                "STN_NO": codes.split("/", maxsplit=1)[0].strip().upper(),
                "Latitude": latitude,
                "Longitude": longitude,
            }
        )
    return tuple(records)
