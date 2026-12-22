"""Normalize road-transport, camera, and traffic-light payloads."""

from datetime import UTC, datetime
from typing import Any, cast

from backend.features.shared.presenter_utils import (
    _coordinate,
    _first_text,
    _identifier,
    _number,
    _records,
)
from backend.features.transport.camera_locations import camera_locations
from backend.features.transport.speed_camera_locations import speed_camera_locations
from backend.features.transport.svy21 import svy21_to_wgs84


def travel_times_view(payload: Any) -> dict[str, Any]:
    """Normalize LTA expressway travel-time records.

    Args:
        payload: Provider response containing journey records.

    Returns:
        Journey summaries and the current update timestamp.

    Examples:
        >>> travel_times_view([])["journeys"]
        []
    """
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
    """Normalize Data.gov.sg traffic-camera data.

    Args:
        payload: Camera records or a response containing a camera list.

    Returns:
        Camera records with identifiers, names, coordinates, and image details.

    Examples:
        >>> cameras_view([])["cameras"]
        []
    """
    records = _records(payload)
    if records and isinstance(records[0].get("cameras"), list):
        records = [
            camera for camera in records[0]["cameras"] if isinstance(camera, dict)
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
                "image_url": record.get("image") or record.get("ImageLink") or "",
                "captured_at": record.get("timestamp"),
            }
        )
    return {"cameras": cameras}


def vehicular_structures_view(payload: Any) -> list[dict[str, Any]]:
    """Convert LTA structure GeoJSON into frontend polygon records.

    Args:
        payload: GeoJSON features containing Polygon or MultiPolygon geometry.

    Returns:
        Structures with names, types, and valid latitude/longitude rings.

    Examples:
        >>> vehicular_structures_view({"features": []})
        []
    """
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
            else [
                ring
                for polygon in coordinates
                if isinstance(polygon, list)
                for ring in polygon
            ]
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
    """Find a record value using a case-insensitive field name.

    Args:
        record: Provider record to inspect.
        field: Field name to match.

    Returns:
        The first value with a matching key, or ``None``.
    """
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
    """Convert LTA faulty-light SVY21 records into styled map points.

    Args:
        payload: Provider records containing SVY21 coordinates and alarm type.

    Returns:
        Map points for records with convertible coordinates.

    Examples:
        >>> faulty_traffic_lights_view([])
        []
    """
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
            if numeric_alarm_type is not None and numeric_alarm_type.is_integer()
            else str(raw_alarm_type or "").strip()
        )
        alarm = _FAULTY_LIGHT_ALARMS.get(alarm_type)
        if alarm is None:
            alarm_label = f"Technical alarm type {alarm_type or 'unknown'}"
            category = "faulty-light-other"
        else:
            alarm_label, category = alarm

        light_id = _first_text(
            record,
            "TrafficLightID",
            "TrafficLightId",
            "trafficLightCode",
            "id",
        ) or str(index + 1)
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
    """Build transport metrics, map points, structures, and incident alerts.

    Args:
        payloads: Transport provider payloads keyed by feed name.

    Returns:
        The normalized transport dashboard data.

    Examples:
        >>> view = transport_view({})
        >>> view["incidents"]
        []
    """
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
                geometry.get("coordinates", []) if isinstance(geometry, dict) else []
            )
            for coordinate in coordinates[:500]:
                values = (
                    coordinate.split() if isinstance(coordinate, str) else coordinate
                )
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
    faulty_light_points = faulty_traffic_lights_view(payloads.get("faulty_lights"))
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
            *[{**camera, "category": "camera"} for camera in cameras["cameras"]],
            *incident_points,
            *vms_points,
            *speed_camera_points,
            *faulty_light_points,
        ],
        "incidents": alerts,
        "train_status": [],
        "structures": structures,
    }
