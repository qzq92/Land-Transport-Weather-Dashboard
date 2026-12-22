"""Normalize rail status and station-crowding provider payloads."""

from datetime import UTC, datetime, timedelta
from typing import Any

from backend.features.shared.presenter_utils import _first_text, _identifier, _records
from backend.features.transit.station_locations import station_name_for


def rail_status_view(payload: Any) -> dict[str, Any]:
    """Normalize aggregate LTA rail-service status for the dashboard.

    Args:
        payload: Provider response, optionally wrapped in a ``value`` object.

    Returns:
        A state and summary describing service status.

    Examples:
        >>> rail_status_view({"Status": 1})["state"]
        'normal'
    """
    root = payload.get("value", payload) if isinstance(payload, dict) else {}
    if not isinstance(root, dict):
        return {
            "state": "unknown",
            "summary": "Rail service status is unavailable",
        }
    status = root.get("Status", root.get("status"))
    if status == 1:
        return {
            "state": "normal",
            "summary": "All train services are operational",
        }
    return {
        "state": "disrupted",
        "summary": "Rail service disruption reported",
    }


_FORECAST_INTERVAL_MINUTES = 30


def _advance_timestamp(value: str, minutes: int) -> str | None:
    """Add minutes to an ISO timestamp while preserving its offset.

    Args:
        value: ISO-formatted timestamp.
        minutes: Number of minutes to add.

    Returns:
        The adjusted ISO timestamp, or ``None`` if parsing fails.
    """
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return (parsed + timedelta(minutes=minutes)).isoformat()


def _crowd_interval(record: dict[str, Any]) -> tuple[str | None, str | None]:
    """Read a crowd interval, deriving forecast end time when needed.

    Args:
        record: LTA crowd record containing realtime or forecast timestamps.

    Returns:
        Start and end timestamps, with a 30-minute forecast end when applicable.
    """
    start = _first_text(record, "StartTime", "Start")
    end = _first_text(record, "EndTime", "End")
    if start and not end:
        end = _advance_timestamp(start, _FORECAST_INTERVAL_MINUTES)
    return start, end


def _crowd_station(record: dict[str, Any]) -> tuple[str, str]:
    """Resolve the station code and display name from a crowd record.

    Args:
        record: LTA crowd record.

    Returns:
        The normalized station code and its name, if known.
    """
    raw = str(
        record.get("Station")
        or record.get("StationCode")
        or record.get("StationName")
        or "Station"
    ).strip()
    token = raw.split()[0] if raw else "Station"
    code = token.split("/")[0].upper() or "Station"
    name = station_name_for(code)
    if not name and " " in raw:
        name = raw[len(token) :].strip()
    return code, name


_CROWD_LEVEL_ALIASES = {
    "l": "low",
    "low": "low",
    "m": "moderate",
    "mod": "moderate",
    "moderate": "moderate",
    "h": "high",
    "high": "high",
}


def _crowd_level(raw: str) -> str:
    """Map an LTA crowd code or label to a normalized crowd level.

    Args:
        raw: Provider crowd-level value.

    Returns:
        ``low``, ``moderate``, ``high``, or ``unknown``.
    """
    normalized = raw.strip().lower()
    if normalized in {"na", "n/a", "nil"}:
        return "unknown"
    if normalized in _CROWD_LEVEL_ALIASES:
        return _CROWD_LEVEL_ALIASES[normalized]
    return next(
        (
            candidate
            for candidate in ("low", "moderate", "high")
            if candidate in normalized
        ),
        "unknown",
    )


_NESTED_CROWD_KEYS = (
    "Stations",
    "stations",
    "Intervals",
    "intervals",
    "Interval",
    "interval",
)


def _looks_like_crowd_record(record: dict[str, Any]) -> bool:
    """Check whether a dictionary contains station, crowd, or interval fields.

    Args:
        record: Candidate provider record.

    Returns:
        Whether it has at least one recognized crowd-record field.
    """
    return any(
        key in record
        for key in (
            "Station",
            "StationCode",
            "CrowdLevel",
            "Start",
            "StartTime",
            "Interval",
            "Intervals",
        )
    )


def _nested_crowd_items(record: dict[str, Any]) -> list[dict[str, Any]]:
    """Find the first nested station or interval list on a record.

    Args:
        record: Candidate parent crowd record.

    Returns:
        A recognized list of nested crowd records, or an empty list.
    """
    for key in _NESTED_CROWD_KEYS:
        value = record.get(key)
        if (
            isinstance(value, list)
            and value
            and all(isinstance(item, dict) for item in value)
            and any(_looks_like_crowd_record(item) for item in value)
        ):
            return value
    return []


def _flatten_crowd_record(record: dict[str, Any]) -> list[dict[str, Any]]:
    """Expand nested station and interval lists into leaf records.

    Parent fields are merged into each child so shared line or station data is
    retained.

    Args:
        record: Parent or leaf crowd record.

    Returns:
        Leaf records containing the inherited and nested fields.
    """
    nested_items = _nested_crowd_items(record)
    if not nested_items:
        return [record] if _looks_like_crowd_record(record) else []
    parent = {
        key: value for key, value in record.items() if key not in _NESTED_CROWD_KEYS
    }
    leaves: list[dict[str, Any]] = []
    for item in nested_items:
        leaves.extend(_flatten_crowd_record({**parent, **item}))
    return leaves


def _crowd_records(payload: Any) -> list[dict[str, Any]]:
    """Flatten nested PCDForecast station and interval records.

    Args:
        payload: Provider payload containing crowd records.

    Returns:
        Leaf crowd records extracted from the payload.
    """
    expanded: list[dict[str, Any]] = []
    for record in _records(payload):
        expanded.extend(_flatten_crowd_record(record))
    return expanded


def crowding_view(payload: Any) -> dict[str, Any]:
    """Normalize LTA platform-crowding records for the dashboard.

    Args:
        payload: Realtime or forecast crowding provider payload.

    Returns:
        Normalized station readings and the current generation timestamp.

    Examples:
        >>> crowding_view([])["readings"]
        []
    """
    readings = []
    for index, record in enumerate(_crowd_records(payload)):
        level = _crowd_level(
            str(record.get("CrowdLevel") or record.get("Level") or "unknown")
        )
        station, station_name = _crowd_station(record)
        start_time, end_time = _crowd_interval(record)
        readings.append(
            {
                "id": _identifier(record, f"crowd-{index}"),
                "station": station,
                "station_name": station_name,
                "line": str(record.get("TrainLine") or record.get("Line") or ""),
                "level": level,
                "start_time": start_time,
                "end_time": end_time,
            }
        )
    return {"readings": readings, "updated_at": datetime.now(UTC).isoformat()}
