"""Pure transformations from provider payloads to frontend view models."""

import re
from datetime import UTC, datetime, timedelta
from math import asin, cos, radians, sin, sqrt
from typing import Any, cast

from backend.camera_locations import camera_locations
from backend.contracts import DataGovPayload
from backend.speed_camera_locations import speed_camera_locations
from backend.station_locations import station_location_records, station_name_for
from backend.svy21 import svy21_to_wgs84


def _records(payload: Any) -> list[dict[str, Any]]:
    """Find the first common list-of-records shape in a provider payload."""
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
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _location_pair(value: Any) -> tuple[float | None, float | None]:
    """Parse an LTA ``lat lon`` or ``lat,lon`` coordinate string."""
    if not isinstance(value, str):
        return None, None
    parts = value.replace(",", " ").split()
    if len(parts) < 2:
        return None, None
    return _number(parts[0]), _number(parts[1])


def _coordinate(
    record: dict[str, Any],
) -> tuple[float | None, float | None]:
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


def search_places(payload: Any) -> list[dict[str, Any]]:
    """Normalize OneMap search records."""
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
    """Normalize nearby facilities and optional bus arrivals by distance."""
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
                    geometry.get("coordinates")
                    if isinstance(geometry, dict)
                    else None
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
            distance = _number(
                record.get("distance", record.get("Distance"))
            )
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


def weather_view(payloads: dict[str, Any]) -> dict[str, Any]:
    """Build weather metrics and sensor points from Data.gov.sg V2 feeds."""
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
    """Normalize the latest georeferenced 70 km weather-radar image."""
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
    """Normalize lightning observations and active flood notices."""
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


def rail_status_view(payload: Any) -> dict[str, Any]:
    """Normalize the aggregate LTA rail-service status for the dashboard."""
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


def environment_view(payloads: dict[str, Any]) -> dict[str, Any]:
    """Create a conservative environment view from heterogeneous feeds."""
    metrics: list[dict[str, Any]] = []
    regions: list[dict[str, Any]] = []
    readings: list[dict[str, Any]] = []
    uv_series: list[dict[str, Any]] = []
    for metric, payload in payloads.items():
        root = payload.get("data", payload) if isinstance(payload, dict) else {}
        if metric == "psi":
            metadata = (
                root.get("regionMetadata", [])
                if isinstance(root, dict)
                else []
            )
            locations = {
                str(region.get("name")): region.get("labelLocation", {})
                for region in metadata
                if isinstance(region, dict)
            }
            items = root.get("items", []) if isinstance(root, dict) else []
            psi_readings = (
                items[0].get("readings", {})
                if items and isinstance(items[0], dict)
                else {}
            )
            values_by_region = (
                psi_readings.get("psi_twenty_four_hourly", {})
                if isinstance(psi_readings, dict)
                else {}
            )
            values = [
                numeric_value
                for raw_value in values_by_region.values()
                if (numeric_value := _number(raw_value)) is not None
            ] if isinstance(values_by_region, dict) else []
            for region, value in values_by_region.items():
                location = locations.get(str(region), {})
                latitude, longitude = _coordinate(
                    location if isinstance(location, dict) else {}
                )
                numeric_value = _number(value)
                if latitude is None or longitude is None or numeric_value is None:
                    continue
                regions.append(
                    {
                        "id": f"psi-{region}",
                        "name": str(region).title(),
                        "latitude": latitude,
                        "longitude": longitude,
                        "psi": round(numeric_value),
                        "pollutant": "24-hour PSI",
                    }
                )
            metrics.append(
                {
                    "id": metric,
                    "label": "PSI",
                    "value": round(sum(values) / len(values), 1) if values else "—",
                    "status": "neutral",
                }
            )
            continue

        if metric == "uv":
            records = root.get("records", []) if isinstance(root, dict) else []
            index_values = [
                index
                for record in records
                if isinstance(record, dict)
                for index in record.get("index", [])
                if isinstance(index, dict)
            ]
            values = [
                value
                for index in index_values
                if (value := _number(index.get("value"))) is not None
            ]
            uv_series.extend(
                {
                    "timestamp": str(index.get("hour") or ""),
                    "value": value,
                }
                for index in index_values
                if (value := _number(index.get("value"))) is not None
            )
            metrics.append(
                {
                    "id": metric,
                    "label": "UV",
                    "value": values[0] if values else "—",
                    "unit": "index",
                    "status": "neutral",
                }
            )
            continue

        if metric == "wbgt":
            records = root.get("records", []) if isinstance(root, dict) else []
            wbgt_values: list[float] = []
            for record in records:
                if not isinstance(record, dict):
                    continue
                item = record.get("item", {})
                station_readings = (
                    item.get("readings", []) if isinstance(item, dict) else []
                )
                observed_at = record.get("datetime") or record.get("updatedTimestamp")
                for index, reading in enumerate(station_readings):
                    if not isinstance(reading, dict):
                        continue
                    value = _number(reading.get("wbgt"))
                    if value is None:
                        continue
                    wbgt_values.append(value)
                    station = reading.get("station", {})
                    station = station if isinstance(station, dict) else {}
                    latitude, longitude = _coordinate(reading)
                    if latitude is None or longitude is None:
                        latitude, longitude = _coordinate(station)
                    if latitude is None or longitude is None:
                        continue
                    readings.append(
                        {
                            "id": f"wbgt-{station.get('id', index)}",
                            "name": station.get("name", "WBGT station"),
                            "latitude": latitude,
                            "longitude": longitude,
                            "metric": "wbgt",
                            "unit": "°C",
                            "value": value,
                            "detail": str(reading.get("heatStress") or "") or None,
                            "observed_at": observed_at,
                        }
                    )
            metrics.append(
                {
                    "id": metric,
                    "label": "WBGT",
                    "value": round(sum(wbgt_values) / len(wbgt_values), 1)
                    if wbgt_values
                    else "—",
                    "unit": "°C",
                    "status": "neutral",
                }
            )
            continue

        records = _records(payload)
        numeric_values: list[float] = []
        for record in records:
            record_readings = record.get("readings", record)
            if isinstance(record_readings, dict):
                for reading_value in record_readings.values():
                    if isinstance(reading_value, dict):
                        numeric_values.extend(
                            number
                            for number in (
                                _number(item) for item in reading_value.values()
                            )
                            if number is not None
                        )
                    else:
                        number = _number(reading_value)
                        if number is not None:
                            numeric_values.append(number)
        summary_value: float | str = (
            round(sum(numeric_values) / len(numeric_values), 1)
            if numeric_values
            else "—"
        )
        metrics.append(
            {
                "id": metric,
                "label": metric.upper(),
                "value": summary_value,
                "status": "neutral",
            }
        )
    return {
        "metrics": metrics,
        "regions": regions,
        "readings": readings,
        "uv_index": uv_series,
    }


def _cluster_attribute(properties: dict[str, Any], key: str) -> str | None:
    """Read a cluster field from GeoJSON properties or KML Description HTML."""
    value = properties.get(key)
    if value not in (None, ""):
        return str(value).strip() or None
    description = properties.get("Description")
    if not isinstance(description, str):
        return None
    match = re.search(
        rf"<th>\s*{re.escape(key)}\s*</th>\s*<td>(.*?)</td>",
        description,
        flags=re.IGNORECASE | re.DOTALL,
    )
    if not match:
        return None
    text = re.sub(r"<[^>]+>", "", match.group(1))
    text = re.sub(r"\s+", " ", text).strip()
    return text or None


def health_clusters_view(payloads: dict[str, Any]) -> list[dict[str, Any]]:
    """Return concise dengue and Zika cluster summaries for the dashboard."""
    clusters: list[dict[str, Any]] = []
    for disease, payload in payloads.items():
        features = payload.get("features", []) if isinstance(payload, dict) else []
        for index, feature in enumerate(features):
            properties = feature.get("properties", {}) if isinstance(feature, dict) else {}
            if not isinstance(properties, dict):
                continue
            cases = _number(_cluster_attribute(properties, "CASE_SIZE"))
            object_id = (
                _cluster_attribute(properties, "OBJECTID")
                or _cluster_attribute(properties, "CLUSTER_ID")
                or index
            )
            location = (
                _cluster_attribute(properties, "LOCALITY")
                or _cluster_attribute(properties, "NAME")
                or properties.get("Name")
            )
            if isinstance(location, str) and location.lower().startswith("kml_"):
                location = None
            cluster = {
                "id": f"{disease}-{object_id}",
                "disease": disease,
                "location": location or "Location unavailable",
                "cases": round(cases) if cases is not None else None,
            }
            geometry = feature.get("geometry", {}) if isinstance(feature, dict) else {}
            coordinates = geometry.get("coordinates") if isinstance(geometry, dict) else None
            points = list(_coordinate_pairs(coordinates))
            if points:
                cluster["longitude"] = round(
                    sum(point[0] for point in points) / len(points),
                    6,
                )
                cluster["latitude"] = round(
                    sum(point[1] for point in points) / len(points),
                    6,
                )
            clusters.append(cluster)
    return sorted(
        clusters,
        key=lambda cluster: cluster["cases"] or 0,
        reverse=True,
    )


def _coordinate_pairs(value: Any) -> Any:
    """Yield longitude/latitude pairs from GeoJSON geometry coordinates."""
    if not isinstance(value, list):
        return
    if (
        len(value) >= 2
        and _number(value[0]) is not None
        and _number(value[1]) is not None
    ):
        yield float(value[0]), float(value[1])
        return
    for child in value:
        yield from _coordinate_pairs(child)


def travel_times_view(payload: Any) -> dict[str, Any]:
    """Normalize LTA expressway travel-time records."""
    journeys = []
    for index, record in enumerate(_records(payload)):
        minutes = _number(
            record.get("EstTime", record.get("TravelTime", record.get("Minutes")))
        )
        journeys.append(
            {
                "id": _identifier(record, f"journey-{index}"),
                "expressway": str(
                    record.get("Name")
                    or record.get("Expressway")
                    or record.get("RoadName")
                    or "Expressway"
                ),
                "direction": str(record.get("Direction") or ""),
                "start": str(record.get("StartPoint") or record.get("Start") or ""),
                "end": str(record.get("EndPoint") or record.get("End") or ""),
                "minutes": round(minutes or 0),
            }
        )
    return {"journeys": journeys, "updated_at": datetime.now(UTC).isoformat()}


def cameras_view(payload: Any) -> dict[str, Any]:
    """Normalize Data.gov.sg traffic-camera data."""
    records = _records(payload)
    if records and isinstance(records[0].get("cameras"), list):
        records = [
            camera
            for camera in records[0]["cameras"]
            if isinstance(camera, dict)
        ]
    cameras = []
    locations_by_camera_id = camera_locations()
    for index, record in enumerate(records):
        latitude, longitude = _coordinate(record)
        if latitude is None or longitude is None:
            continue
        camera_id = str(
            record.get("camera_id")
            or record.get("CameraID")
            or _identifier(record, f"camera-{index}")
        )
        cameras.append(
            {
                "id": camera_id,
                "name": str(
                    record.get("name")
                    or locations_by_camera_id.get(camera_id)
                    or record.get("CameraID")
                    or record.get("camera_id")
                    or "Traffic camera"
                ),
                "latitude": latitude,
                "longitude": longitude,
                "image_url": record.get("image")
                or record.get("ImageLink")
                or "",
                "captured_at": record.get("timestamp"),
            }
        )
    return {"cameras": cameras}


_FORECAST_INTERVAL_MINUTES = 30


def _first_text(record: dict[str, Any], *keys: str) -> str | None:
    """Return the first non-empty string field from ``record``."""
    for key in keys:
        value = record.get(key)
        if value not in (None, ""):
            return str(value)
    return None


def _advance_timestamp(value: str, minutes: int) -> str | None:
    """Add minutes to an ISO timestamp, preserving the original offset."""
    try:
        parsed = datetime.fromisoformat(value)
    except ValueError:
        return None
    return (parsed + timedelta(minutes=minutes)).isoformat()


def _crowd_interval(record: dict[str, Any]) -> tuple[str | None, str | None]:
    """Read realtime StartTime/EndTime or forecast Start, defaulting to 30 minutes."""
    start = _first_text(record, "StartTime", "Start")
    end = _first_text(record, "EndTime", "End")
    if start and not end:
        end = _advance_timestamp(start, _FORECAST_INTERVAL_MINUTES)
    return start, end


def _crowd_station(record: dict[str, Any]) -> tuple[str, str]:
    """Return a station code and official name for a crowd record."""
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
    """Map LTA crowd codes such as l/m/h onto low/moderate/high."""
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
    """Return True when a dict carries station, crowd, or interval fields."""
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
    """Return the first nested station or interval list on ``record``."""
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
    """Expand nested Stations/Interval lists into one record per interval."""
    nested_items = _nested_crowd_items(record)
    if not nested_items:
        return [record] if _looks_like_crowd_record(record) else []
    parent = {
        key: value
        for key, value in record.items()
        if key not in _NESTED_CROWD_KEYS
    }
    leaves: list[dict[str, Any]] = []
    for item in nested_items:
        leaves.extend(_flatten_crowd_record({**parent, **item}))
    return leaves


def _crowd_records(payload: Any) -> list[dict[str, Any]]:
    """Flatten nested PCDForecast station/interval lists into leaf records."""
    expanded: list[dict[str, Any]] = []
    for record in _records(payload):
        expanded.extend(_flatten_crowd_record(record))
    return expanded


def crowding_view(payload: Any) -> dict[str, Any]:
    """Normalize LTA platform crowd records."""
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


def vehicular_structures_view(payload: Any) -> list[dict[str, Any]]:
    """Normalize LTA structure GeoJSON into frontend polygon records."""
    structures: list[dict[str, Any]] = []
    for index, feature in enumerate(_records(payload)):
        geometry = feature.get("geometry")
        properties = feature.get("properties")
        if not isinstance(geometry, dict) or not isinstance(properties, dict):
            continue
        geometry_type = geometry.get("type")
        coordinates = geometry.get("coordinates")
        if not isinstance(coordinates, list):
            continue
        rings = (
            coordinates
            if geometry_type == "Polygon"
            else [ring for polygon in coordinates if isinstance(polygon, list) for ring in polygon]
            if geometry_type == "MultiPolygon"
            else []
        )
        polygons: list[list[list[float]]] = []
        for ring in rings:
            if not isinstance(ring, list):
                continue
            positions = [
                [float(coordinate[1]), float(coordinate[0])]
                for coordinate in ring
                if isinstance(coordinate, (list, tuple))
                and len(coordinate) >= 2
                and _number(coordinate[0]) is not None
                and _number(coordinate[1]) is not None
            ]
            if len(positions) >= 3:
                polygons.append(positions)
        if not polygons:
            continue
        structures.append(
            {
                "id": str(properties.get("OBJECTID_1") or f"structure-{index}"),
                "name": str(properties.get("STRUCTURE_NAME") or "LTA structure"),
                "structure_type": str(properties.get("TYP_CD") or "Structure"),
                "polygons": polygons,
            }
        )
    return structures


_FAULTY_LIGHT_ALARMS = {
    "2": ("Blackout", "faulty-light-blackout"),
    "13": ("Flashing yellow", "faulty-light-flashing-yellow"),
}


def _record_field_case_insensitive(
    record: dict[str, Any],
    field: str,
) -> Any:
    target = field.casefold()
    return next(
        (
            value
            for key, value in record.items()
            if isinstance(key, str) and key.casefold() == target
        ),
        None,
    )


def faulty_traffic_lights_view(payload: Any) -> list[dict[str, Any]]:
    """Convert LTA faulty-light SVY21 locations into styled map points."""
    points: list[dict[str, Any]] = []
    for index, record in enumerate(_records(payload)):
        easting = _number(_record_field_case_insensitive(record, "xcoordinate"))
        northing = _number(_record_field_case_insensitive(record, "ycoordinate"))
        if easting is None or northing is None:
            continue
        coordinates = svy21_to_wgs84(easting, northing)
        if coordinates is None:
            continue

        raw_alarm_type = _record_field_case_insensitive(record, "type")
        numeric_alarm_type = _number(raw_alarm_type)
        alarm_type = (
            str(int(numeric_alarm_type))
            if numeric_alarm_type is not None
            and numeric_alarm_type.is_integer()
            else str(raw_alarm_type or "").strip()
        )
        alarm = _FAULTY_LIGHT_ALARMS.get(alarm_type)
        if alarm is None:
            alarm_label = f"Technical alarm type {alarm_type or 'unknown'}"
            category = "faulty-light-other"
        else:
            alarm_label, category = alarm

        light_id = (
            _first_text(
                record,
                "TrafficLightID",
                "TrafficLightId",
                "trafficLightCode",
                "id",
            )
            or str(index + 1)
        )
        light_name = (
            _first_text(record, "TrafficLightName", "Name")
            or f"Traffic light {light_id}"
        )
        detail = (
            f"{alarm_label} (technical alarm type {alarm_type})"
            if alarm_type in _FAULTY_LIGHT_ALARMS
            else alarm_label
        )
        points.append(
            {
                "id": f"faulty-light-{light_id}-{index}",
                "name": light_name,
                "latitude": coordinates[0],
                "longitude": coordinates[1],
                "category": category,
                "detail": detail,
            }
        )
    return points


def transport_view(payloads: dict[str, Any]) -> dict[str, Any]:
    """Build summary cards and alert records from transport feeds."""
    incidents = _records(payloads.get("incidents"))
    carparks = _records(payloads.get("carparks"))
    vms = _records(payloads.get("vms"))
    cameras = cameras_view(payloads.get("cameras"))
    structures = vehicular_structures_view(payloads.get("structures"))
    taxi_count = 0
    taxi_points: list[dict[str, Any]] = []
    taxi_payload = payloads.get("taxis")
    if isinstance(taxi_payload, dict):
        for feature in taxi_payload.get("features", []):
            if not isinstance(feature, dict):
                continue
            properties = feature.get("properties", {})
            if isinstance(properties, dict):
                taxi_count = max(
                    taxi_count,
                    int(_number(properties.get("taxi_count")) or 0),
                )
            geometry = feature.get("geometry", {})
            coordinates = (
                geometry.get("coordinates", [])
                if isinstance(geometry, dict)
                else []
            )
            for coordinate in coordinates[:500]:
                values = coordinate.split() if isinstance(coordinate, str) else coordinate
                if not isinstance(values, (list, tuple)) or len(values) < 2:
                    continue
                longitude = _number(values[0])
                latitude = _number(values[1])
                if latitude is None or longitude is None:
                    continue
                taxi_points.append(
                    {
                        "id": f"taxi-{len(taxi_points)}",
                        "name": "Available taxi",
                        "latitude": latitude,
                        "longitude": longitude,
                        "category": "taxi",
                    }
                )
                if len(taxi_points) >= 500:
                    break
            if len(taxi_points) >= 500:
                break
    alerts = [
        {
            "id": _identifier(record, f"incident-{index}"),
            "title": str(
                record.get("Message")
                or record.get("Type")
                or record.get("Summary")
                or "Road incident"
            ),
            "detail": record.get("RoadName") or record.get("Location"),
            "severity": "warning",
        }
        for index, record in enumerate(incidents)
    ]
    incident_points = [
        {
            "id": f"incident-{index}",
            "name": str(record.get("Type") or "Road incident"),
            "latitude": latitude,
            "longitude": longitude,
            "category": "incident",
            "detail": record.get("Message"),
        }
        for index, record in enumerate(incidents)
        if (latitude := _coordinate(record)[0]) is not None
        if (longitude := _coordinate(record)[1]) is not None
    ]
    vms_points = [
        {
            "id": f"vms-{index}",
            "name": "Variable message sign",
            "latitude": latitude,
            "longitude": longitude,
            "category": "vms",
            "detail": record.get("Message"),
        }
        for index, record in enumerate(vms)
        if (latitude := _coordinate(record)[0]) is not None
        if (longitude := _coordinate(record)[1]) is not None
    ]
    speed_camera_records = _records(payloads.get("speed_cameras"))
    if not speed_camera_records:
        speed_camera_records = [
            cast(dict[str, Any], camera) for camera in speed_camera_locations()
        ]
    speed_camera_points = [
        {
            "id": f"speed-camera-{index}",
            "name": camera["location"],
            "latitude": camera["latitude"],
            "longitude": camera["longitude"],
            "category": "speed-camera",
            "detail": camera["type"],
        }
        for index, camera in enumerate(speed_camera_records)
    ]
    faulty_light_points = faulty_traffic_lights_view(
        payloads.get("faulty_lights")
    )
    return {
        "metrics": [
            {
                "id": "taxis",
                "label": "Available taxis",
                "value": taxi_count,
                "status": "neutral",
            },
            {
                "id": "cameras",
                "label": "Cameras",
                "value": len(cameras["cameras"]),
                "status": "neutral",
            },
            {
                "id": "carparks",
                "label": "Carparks reporting",
                "value": len(carparks),
                "status": "neutral",
            },
            {
                "id": "incidents",
                "label": "Road incidents",
                "value": len(incidents),
                "status": "warning" if incidents else "good",
            },
            {
                "id": "vms",
                "label": "VMS boards",
                "value": len(vms),
                "status": "neutral",
            },
        ],
        "points": [
            *taxi_points,
            *[
                {**camera, "category": "camera"}
                for camera in cameras["cameras"]
            ],
            *incident_points,
            *vms_points,
            *speed_camera_points,
            *faulty_light_points,
        ],
        "incidents": alerts,
        "train_status": [],
        "structures": structures,
    }
