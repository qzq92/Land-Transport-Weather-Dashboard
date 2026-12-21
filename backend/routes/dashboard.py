"""Aggregated dashboard endpoint."""

from datetime import UTC, datetime

from fastapi import APIRouter, Request

from backend.contracts import DashboardResponse
from backend.presenters import (
    cameras_view,
    environment_view,
    health_clusters_view,
    rail_status_view,
    transport_view,
    weather_alerts_view,
    weather_view,
)
from backend.routes._shared import _service
from backend.services import (
    EnvironmentService,
    TransitService,
    TransportService,
    WeatherService,
    gather_named,
)

router = APIRouter()


@router.get(
    "/dashboard",
    tags=["dashboard"],
)
async def dashboard(request: Request) -> DashboardResponse:
    """Aggregate key dashboard feeds with partial-failure semantics."""
    weather: WeatherService = _service(request, "weather")
    environment: EnvironmentService = _service(request, "environment")
    transport: TransportService = _service(request, "transport")
    transit: TransitService = _service(request, "transit")
    data, errors = await gather_named(
        {
            "temperature": lambda: weather.realtime("air-temperature"),
            "rainfall": lambda: weather.realtime("rainfall"),
            "humidity": lambda: weather.realtime("relative-humidity"),
            "wind_speed": lambda: weather.realtime("wind-speed"),
            "lightning": lambda: weather.alert("lightning"),
            "flood": lambda: weather.alert("flood"),
            "forecast": lambda: weather.forecast("24-hour"),
            "psi": lambda: environment.index("psi"),
            "cameras": lambda: transport.resource("cameras"),
            "incidents": lambda: transport.resource("incidents"),
            "taxis": lambda: transport.resource("taxis"),
            "faulty_lights": lambda: transport.resource("faulty-lights"),
            "dengue": lambda: environment.clusters("dengue"),
            "zika": lambda: environment.clusters("zika"),
            "rail_status": lambda: transit.rail("status", None),
        }
    )
    provider_data = {
        name: value.get("data")
        for name, value in data.items()
        if isinstance(value, dict)
    }
    weather_data = weather_view(
        {
            "air-temperature": provider_data.get("temperature", {}),
            "rainfall": provider_data.get("rainfall", {}),
            "relative-humidity": provider_data.get("humidity", {}),
            "wind-speed": provider_data.get("wind_speed", {}),
        }
    )
    environment_data = environment_view(
        {"psi": provider_data.get("psi", {})}
    )
    transport_data = transport_view(
        {
            "incidents": provider_data.get("incidents", {}),
            "taxis": provider_data.get("taxis", {}),
        }
    )
    camera_data = cameras_view(provider_data.get("cameras", {}))
    weather_alerts = weather_alerts_view(
        {
            "lightning": provider_data.get("lightning", {}),
            "flood": provider_data.get("flood", {}),
        }
    )
    forecast_payload = provider_data.get("forecast") or {}
    forecast_root = forecast_payload.get("data", {})
    forecast_records = (
        forecast_root.get("records", [])
        if isinstance(forecast_root, dict)
        else []
    )
    forecast_general = (
        forecast_records[0].get("general", {})
        if forecast_records and isinstance(forecast_records[0], dict)
        else {}
    )
    incidents_by_type: dict[str, int] = {}
    incidents_payload = provider_data.get("incidents") or {}
    for incident in incidents_payload.get("value", []):
        if isinstance(incident, dict):
            incident_type = str(incident.get("Type") or "Other")
            incidents_by_type[incident_type] = (
                incidents_by_type.get(incident_type, 0) + 1
            )
    faulty_lights_payload = provider_data.get("faulty_lights") or {}
    faulty_lights = faulty_lights_payload.get("value", [])
    generated_at = datetime.now(tz=UTC)
    rail_status = rail_status_view(provider_data.get("rail_status", {}))
    rail_status["updated_at"] = generated_at.isoformat()
    dashboard_data = {
        "metrics": [
            *weather_data["metrics"],
            *environment_data["metrics"],
            *transport_data["metrics"],
        ],
        "alerts": transport_data["incidents"],
        "map_points": [
            *[
                {**camera, "category": "camera"}
                for camera in camera_data["cameras"]
            ],
            *transport_data["points"],
        ],
        "checkpoint_cameras": [
            camera
            for camera in camera_data["cameras"]
            if camera["id"] in {"2701", "4713"}
        ],
        "rail_status": rail_status,
        "operations": {
            "flood_alerts": sum(
                alert["id"].startswith("flood-") for alert in weather_alerts
            ),
            "lightning_observations": sum(
                alert["id"].startswith("lightning-") for alert in weather_alerts
            ),
            "forecast": forecast_general,
            "traffic": {
                **incidents_by_type,
                "Faulty traffic lights": len(faulty_lights)
                if isinstance(faulty_lights, list)
                else 0,
            },
            "clusters": health_clusters_view(
                {
                    "dengue": provider_data.get("dengue", {}),
                    "zika": provider_data.get("zika", {}),
                }
            ),
        },
    }
    return DashboardResponse(
        data=dashboard_data,
        errors=errors,
        generated_at=generated_at,
    )
