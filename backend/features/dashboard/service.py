"""Application service for the cross-domain dashboard."""

from datetime import UTC, datetime
from typing import Any

from backend.contracts import DashboardResponse
from backend.features.environment.service import EnvironmentService
from backend.features.shared.aggregation import gather_named
from backend.features.transit.service import TransitService
from backend.features.transport.service import TransportService
from backend.features.weather.service import WeatherService
from backend.presenters import (
    cameras_view,
    environment_view,
    health_clusters_view,
    rail_status_view,
    transport_view,
    weather_alerts_view,
    weather_view,
)


class DashboardService:
    """Aggregate dashboard data from its contributing feature services."""

    def __init__(
        self,
        weather: WeatherService,
        environment: EnvironmentService,
        transport: TransportService,
        transit: TransitService,
    ) -> None:
        self.weather = weather
        self.environment = environment
        self.transport = transport
        self.transit = transit

    async def get_dashboard(self) -> DashboardResponse:
        """Return the dashboard view with partial-failure semantics."""
        responses, errors = await gather_named(
            {
                "temperature": lambda: self.weather.realtime("air-temperature"),
                "rainfall": lambda: self.weather.realtime("rainfall"),
                "humidity": lambda: self.weather.realtime("relative-humidity"),
                "wind_speed": lambda: self.weather.realtime("wind-speed"),
                "lightning": lambda: self.weather.alert("lightning"),
                "flood": lambda: self.weather.alert("flood"),
                "forecast": lambda: self.weather.forecast("24-hour"),
                "psi": lambda: self.environment.index("psi"),
                "cameras": lambda: self.transport.resource("cameras"),
                "incidents": lambda: self.transport.resource("incidents"),
                "taxis": lambda: self.transport.resource("taxis"),
                "faulty_lights": lambda: self.transport.resource("faulty-lights"),
                "dengue": lambda: self.environment.clusters("dengue"),
                "zika": lambda: self.environment.clusters("zika"),
                "rail_status": lambda: self.transit.rail("status", None),
            }
        )
        provider_data = {
            name: value.get("data")
            for name, value in responses.items()
            if isinstance(value, dict)
        }
        generated_at = datetime.now(tz=UTC)
        return DashboardResponse(
            data=_dashboard_data(provider_data, generated_at),
            errors=errors,
            generated_at=generated_at,
        )


def _dashboard_data(
    provider_data: dict[str, Any],
    generated_at: datetime,
) -> dict[str, Any]:
    weather_data = weather_view(
        {
            "air-temperature": provider_data.get("temperature", {}),
            "rainfall": provider_data.get("rainfall", {}),
            "relative-humidity": provider_data.get("humidity", {}),
            "wind-speed": provider_data.get("wind_speed", {}),
        }
    )
    environment_data = environment_view({"psi": provider_data.get("psi", {})})
    transport_data = transport_view(
        {
            "incidents": provider_data.get("incidents", {}),
            "taxis": provider_data.get("taxis", {}),
        }
    )
    cameras = cameras_view(provider_data.get("cameras", {}))["cameras"]
    alerts = weather_alerts_view(
        {
            "lightning": provider_data.get("lightning", {}),
            "flood": provider_data.get("flood", {}),
        }
    )
    incident_counts = _incident_counts(provider_data.get("incidents"))
    faulty_light_count = _faulty_light_count(provider_data.get("faulty_lights"))
    rail_status = rail_status_view(provider_data.get("rail_status", {}))
    rail_status["updated_at"] = generated_at.isoformat()

    return {
        "metrics": [
            *weather_data["metrics"],
            *environment_data["metrics"],
            *transport_data["metrics"],
        ],
        "alerts": transport_data["incidents"],
        "map_points": [
            *[{**camera, "category": "camera"} for camera in cameras],
            *transport_data["points"],
        ],
        "checkpoint_cameras": [
            camera for camera in cameras if camera["id"] in {"2701", "4713"}
        ],
        "rail_status": rail_status,
        "operations": {
            "flood_alerts": sum(
                alert["id"].startswith("flood-") for alert in alerts
            ),
            "lightning_observations": sum(
                alert["id"].startswith("lightning-") for alert in alerts
            ),
            "forecast": _forecast_general(provider_data.get("forecast")),
            "traffic": {
                **incident_counts,
                "Faulty traffic lights": faulty_light_count,
            },
            "clusters": health_clusters_view(
                {
                    "dengue": provider_data.get("dengue", {}),
                    "zika": provider_data.get("zika", {}),
                }
            ),
        },
    }


def _forecast_general(payload: Any) -> Any:
    if not isinstance(payload, dict):
        return {}
    data = payload.get("data", {})
    if not isinstance(data, dict):
        return {}
    records = data.get("records", [])
    if not isinstance(records, list) or not records:
        return {}
    first_record = records[0]
    return first_record.get("general", {}) if isinstance(first_record, dict) else {}


def _incident_counts(payload: Any) -> dict[str, int]:
    incidents = payload.get("value", []) if isinstance(payload, dict) else []
    counts: dict[str, int] = {}
    for incident in incidents if isinstance(incidents, list) else []:
        if isinstance(incident, dict):
            incident_type = str(incident.get("Type") or "Other")
            counts[incident_type] = counts.get(incident_type, 0) + 1
    return counts


def _faulty_light_count(payload: Any) -> int:
    lights = payload.get("value", []) if isinstance(payload, dict) else []
    return len(lights) if isinstance(lights, list) else 0
