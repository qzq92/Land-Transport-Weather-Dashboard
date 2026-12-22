"""Normalize weather observations, radar images, and alert feeds."""

from typing import Any

from backend.contracts import DataGovPayload
from backend.features.shared.presenter_utils import _coordinate, _number


def weather_view(payloads: dict[str, Any]) -> dict[str, Any]:
    """Build weather metrics and sensor readings from Data.gov.sg V2 feeds.

    Args:
        payloads: Weather provider payloads keyed by metric name.

    Returns:
        Dashboard metrics and geolocated station readings.

    Raises:
        KeyError: A payload key is not a supported weather metric.

    Examples:
        >>> weather_view({})
        {'metrics': [], 'readings': []}
    """
    metrics: list[dict[str, Any]] = []
    readings: list[dict[str, Any]] = []
    units = {
        "air-temperature": "°C",
        "rainfall": "mm",
        "relative-humidity": "%",
        "wind-speed": "km/h",
    }
    labels = {
        "air-temperature": "Temperature",
        "rainfall": "Rainfall",
        "relative-humidity": "Humidity",
        "wind-speed": "Wind speed",
    }
    for metric, payload in payloads.items():
        root = payload.get("data", payload) if isinstance(payload, dict) else {}
        stations = root.get("stations", []) if isinstance(root, dict) else []
        station_map = {
            str(station.get("id")): station
            for station in stations
            if isinstance(station, dict)
        }
        groups = root.get("readings", []) if isinstance(root, dict) else []
        group = groups[0] if groups and isinstance(groups[0], dict) else {}
        values: list[float] = []
        for index, item in enumerate(group.get("data", [])):
            if not isinstance(item, dict):
                continue
            value = _number(item.get("value"))
            station_id = str(item.get("stationId", index))
            station = station_map.get(station_id, {})
            latitude, longitude = _coordinate(station)
            if value is None:
                continue
            values.append(value)
            if latitude is not None and longitude is not None:
                readings.append(
                    {
                        "id": f"{metric}-{station_id}",
                        "name": station.get("name", station_id),
                        "latitude": latitude,
                        "longitude": longitude,
                        "metric": metric,
                        "unit": units[metric],
                        "value": value,
                        "observed_at": group.get("timestamp"),
                    }
                )
        average = round(sum(values) / len(values), 1) if values else "—"
        metrics.append(
            {
                "id": metric,
                "label": labels[metric],
                "value": average,
                "unit": units[metric],
                "status": "neutral",
            }
        )
    return {"metrics": metrics, "readings": readings}


def weather_radar_view(payload: DataGovPayload) -> dict[str, Any] | None:
    """Normalize the latest georeferenced 70 km weather-radar image.

    Args:
        payload: Data.gov.sg radar response.

    Returns:
        Image URL and radar metadata, or ``None`` for an incomplete payload.

    Examples:
        >>> weather_radar_view({}) is None
        True
    """
    if not isinstance(payload, dict):
        return None
    data = payload.get("data")
    if not isinstance(data, dict):
        return None
    records = data.get("records")
    if not isinstance(records, list):
        return None
    valid_records = [record for record in records if isinstance(record, dict)]
    if not valid_records:
        return None
    record = max(valid_records, key=lambda item: str(item.get("timestamp", "")))
    image = record.get("image")
    projection = data.get("projection")
    boundary = data.get("boundaryBox")
    if (
        not isinstance(image, dict)
        or not isinstance(projection, dict)
        or not isinstance(boundary, dict)
    ):
        return None
    centre = projection.get("center")
    upper_left = boundary.get("upperLeft")
    lower_right = boundary.get("lowerRight")
    if (
        not isinstance(centre, dict)
        or not isinstance(upper_left, dict)
        or not isinstance(lower_right, dict)
    ):
        return None
    required = (
        image.get("url"),
        image.get("urlExpiresAt"),
        record.get("timestamp"),
        record.get("updatedTimestamp"),
    )
    if not all(isinstance(value, str) and value for value in required):
        return None
    return {
        "image_url": image["url"],
        "timestamp": record["timestamp"],
        "updated_at": record["updatedTimestamp"],
        "expires_at": image["urlExpiresAt"],
        "range": image.get("range", "70km"),
        "format": image.get("format", "png"),
        "projection": projection.get("type", "Azimuthal Equidistant"),
        "centre": centre,
        "boundary": {
            "upper_left": upper_left,
            "lower_right": lower_right,
            "crs": boundary.get("crs", "EPSG:4326"),
        },
    }


def weather_alerts_view(payloads: dict[str, Any]) -> list[dict[str, Any]]:
    """Normalize lightning observations and active flood notices.

    Args:
        payloads: Alert payloads keyed by alert type.

    Returns:
        Alert records with severity, timestamps, and coordinates when available.

    Examples:
        >>> weather_alerts_view({})
        []
    """
    alerts: list[dict[str, Any]] = []
    for alert_type, payload in payloads.items():
        root = payload.get("data", payload) if isinstance(payload, dict) else {}
        records = root.get("records", []) if isinstance(root, dict) else []
        for record_index, record in enumerate(records):
            if not isinstance(record, dict):
                continue
            item = record.get("item", {})
            readings = item.get("readings", []) if isinstance(item, dict) else []
            if not isinstance(readings, list):
                continue
            observed_at = record.get("datetime") or record.get("updatedTimestamp")
            for reading_index, reading in enumerate(readings):
                if not isinstance(reading, dict):
                    continue
                if alert_type == "lightning":
                    title = str(reading.get("text") or "Lightning detected")
                    detail = str(reading.get("type") or "Lightning observation")
                    severity = "warning"
                else:
                    title = str(
                        reading.get("description")
                        or reading.get("name")
                        or "Flood alert"
                    )
                    detail = str(reading.get("instruction") or "")
                    severity = "critical"
                latitude, longitude = _coordinate(reading)
                if latitude is None or longitude is None:
                    station = reading.get("station")
                    if isinstance(station, dict):
                        latitude, longitude = _coordinate(station)
                alert = {
                    "id": f"{alert_type}-{record_index}-{reading_index}",
                    "title": title,
                    "detail": detail or None,
                    "severity": severity,
                    "updated_at": observed_at,
                }
                if latitude is not None and longitude is not None:
                    alert["latitude"] = latitude
                    alert["longitude"] = longitude
                alerts.append(alert)
    return alerts
