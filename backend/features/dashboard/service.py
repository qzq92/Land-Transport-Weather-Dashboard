"""Application service for the cross-domain dashboard."""

from datetime import UTC, datetime
from typing import Any

from backend.contracts import DashboardResponse
from backend.features.environment.presenters import (
    environment_view,
    health_clusters_view,
)
from backend.features.environment.service import EnvironmentService
from backend.features.land_transport.road.presenters import cameras_view, transport_view
from backend.features.land_transport.road.service import TransportService
from backend.features.land_transport.transit.presenters import rail_status_view
from backend.features.land_transport.transit.service import TransitService
from backend.features.shared.aggregation import gather_named
from backend.features.weather.presenters import weather_alerts_view, weather_view
from backend.features.weather.service import WeatherService


class DashboardService:
    """Aggregate dashboard data from its contributing feature services."""

    def __init__(
        self,
        weather: WeatherService,
        environment: EnvironmentService,
        transport: TransportService,
        transit: TransitService,
    ) -> None:
        """Store the feature services that supply dashboard data.

        Args:
            weather: Service providing weather observations and alerts.
            environment: Service providing environmental and disease data.
            transport: Service providing road transport data.
            transit: Service providing bus and rail data.

        Returns:
            None.

        Examples:
            >>> service = DashboardService(weather, environment, transport, transit)
        """
        self.weather = weather
        self.environment = environment
        self.transport = transport
        self.transit = transit

    async def get_dashboard(self) -> DashboardResponse:
        """Assemble the dashboard using available feature-service responses.

        Individual provider failures are returned in the response's errors
        rather than preventing the other dashboard sections from being built.

        Returns:
            Dashboard data, provider errors, and its generation timestamp.

        Examples:
            >>> dashboard = await service.get_dashboard()
            >>> dashboard.generated_at is not None
            True
        """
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
    """Normalize collected provider payloads into dashboard sections.

    Args:
        provider_data: Successful provider payloads keyed by dashboard resource.
        generated_at: Timestamp attached to the rail-status view.

    Returns:
        Dictionary containing dashboard metrics, alerts, map points, and
        operational summaries.
    """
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
    """Extract the first forecast record's general outlook when present.

    Args:
        payload: Raw forecast provider payload.

    Returns:
        The first record's general forecast, or an empty dictionary when the
        expected payload shape is unavailable.
    """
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
    """Count transport incidents by provider-reported type.

    Args:
        payload: Raw transport incident payload.

    Returns:
        Counts keyed by incident type; malformed records are ignored.
    """
    incidents = payload.get("value", []) if isinstance(payload, dict) else []
    counts: dict[str, int] = {}
    for incident in incidents if isinstance(incidents, list) else []:
        if isinstance(incident, dict):
            incident_type = str(incident.get("Type") or "Other")
            counts[incident_type] = counts.get(incident_type, 0) + 1
    return counts


def _faulty_light_count(payload: Any) -> int:
    """Count faulty traffic-light records in a provider payload.

    Args:
        payload: Raw faulty-traffic-light payload.

    Returns:
        Number of records in its ``value`` list, or zero when unavailable.
    """
    lights = payload.get("value", []) if isinstance(payload, dict) else []
    return len(lights) if isinstance(lights, list) else 0
