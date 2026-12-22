"""Normalize environmental indices and disease-cluster payloads."""

import re
from typing import Any

from backend.features.shared.presenter_utils import _coordinate, _number, _records


def environment_view(payloads: dict[str, Any]) -> dict[str, Any]:
    """Normalize environmental feeds into metrics, regions, and readings.

    Unsupported or malformed provider values are omitted rather than inferred.

    Args:
        payloads: Environmental provider payloads keyed by metric name.

    Returns:
        Dashboard metrics, PSI regions, sensor readings, and UV-index series.

    Examples:
        >>> view = environment_view({})
        >>> view["metrics"]
        []
    """
    metrics: list[dict[str, Any]] = []
    regions: list[dict[str, Any]] = []
    readings: list[dict[str, Any]] = []
    uv_series: list[dict[str, Any]] = []
    for metric, payload in payloads.items():
        root = payload.get("data", payload) if isinstance(payload, dict) else {}
        if metric == "psi":
            metadata = root.get("regionMetadata", []) if isinstance(root, dict) else []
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
            values = (
                [
                    numeric_value
                    for raw_value in values_by_region.values()
                    if (numeric_value := _number(raw_value)) is not None
                ]
                if isinstance(values_by_region, dict)
                else []
            )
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
    """Read a cluster field from GeoJSON properties or KML description HTML.

    Args:
        properties: Feature properties containing structured or HTML data.
        key: Attribute name to extract.

    Returns:
        The trimmed field value, or ``None`` when it is unavailable.
    """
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
    """Normalize dengue and Zika features into dashboard cluster summaries.

    Args:
        payloads: Disease names mapped to GeoJSON-like provider payloads.

    Returns:
        Clusters sorted by case count, with usable coordinates when available.

    Examples:
        >>> health_clusters_view({"dengue": {"features": []}})
        []
    """
    clusters: list[dict[str, Any]] = []
    for disease, payload in payloads.items():
        features = payload.get("features", []) if isinstance(payload, dict) else []
        for index, feature in enumerate(features):
            properties = (
                feature.get("properties", {}) if isinstance(feature, dict) else {}
            )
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
            coordinates = (
                geometry.get("coordinates") if isinstance(geometry, dict) else None
            )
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
    """Recursively yield longitude/latitude pairs from GeoJSON coordinates.

    Args:
        value: Nested coordinate arrays from a geometry.

    Yields:
        Numeric longitude/latitude pairs found in the nested arrays.
    """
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
