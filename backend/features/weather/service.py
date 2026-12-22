"""Weather provider operations."""

from typing import Any, Literal

from backend.conf.loader import CONFIG
from backend.contracts import ApiResponse
from backend.features.environment.presenters import environment_view
from backend.features.environment.service import EnvironmentService
from backend.features.shared.aggregation import collect_api_responses
from backend.features.shared.provider import ProviderService
from backend.features.weather.presenters import weather_alerts_view, weather_view

RealtimeMetric = Literal[
    "air-temperature",
    "rainfall",
    "relative-humidity",
    "wind-speed",
]
WeatherAlertResource = Literal["lightning", "flood"]
class WeatherService(ProviderService):
    """Realtime weather measurements and forecasts."""

    async def realtime(self, metric: RealtimeMetric) -> ApiResponse:
        """Fetch a cached realtime weather measurement.

        Args:
            metric: Realtime metric to retrieve.

        Returns:
            Provider response containing the requested observations.

        Examples:
            >>> temperature = await service.realtime("air-temperature")
        """
        return await self.cached_get(
            f"weather:realtime:{metric}",
            f"{CONFIG['DATA_GOV_REALTIME_API_BASE']}/{metric}",
            headers=self.data_gov_headers(),
            ttl=120,
        )

    async def radar_70km(self) -> ApiResponse:
        """Fetch metadata for the latest 70 km weather-radar image.

        Returns:
            Cached or newly fetched radar-image metadata.

        Examples:
            >>> radar = await service.radar_70km()
        """
        return await self.cached_get(
            "weather:radar:70km",
            CONFIG["WEATHER_RADAR_70KM_URL"],
            params={"date": "", "paginationToken": ""},
            headers=self.data_gov_headers(),
            ttl=240,
            stale_ttl=600,
        )

    async def forecast(
        self,
        period: Literal["2-hour", "24-hour"],
    ) -> ApiResponse:
        """Fetch a cached two-hour or twenty-four-hour weather forecast.

        Args:
            period: Forecast period to retrieve.

        Returns:
            Provider response containing the requested forecast.

        Examples:
            >>> forecast = await service.forecast("24-hour")
        """
        url = {
            "2-hour": CONFIG['WEATHER_2H_FORECAST_URL'],
            "24-hour": CONFIG['WEATHER_24H_FORECAST_URL'],
        }[period]
        return await self.cached_get(
            f"weather:forecast:{period}",
            url,
            headers=self.data_gov_headers(),
            ttl=600,
        )

    async def alert(self, resource: WeatherAlertResource) -> ApiResponse:
        """Fetch a cached lightning-observation or flood-alert feed.

        Args:
            resource: Weather alert resource to retrieve.

        Returns:
            Provider response containing the requested alert feed.

        Examples:
            >>> alerts = await service.alert("flood")
        """
        url = {
            "lightning": CONFIG['LIGHTNING_URL'],
            "flood": CONFIG['FLOOD_ALERTS_URL'],
        }[resource]
        return await self.cached_get(
            f"weather:alert:{resource}",
            url,
            headers=self.data_gov_headers(),
            ttl=120,
        )

    async def realtime_view(
        self,
        environment: EnvironmentService,
    ) -> ApiResponse:
        """Compose weather observations, alerts, and WBGT for the Weather UI.

        Provider failures are reflected in response metadata while available
        measurements and alerts are returned.

        Args:
            environment: Service used to retrieve the WBGT index.

        Returns:
            Normalized weather readings, alerts, metrics, and provider metadata.

        Examples:
            >>> view = await service.realtime_view(environment)
            >>> "readings" in view.data
            True
        """
        metrics = (
            "air-temperature",
            "rainfall",
            "relative-humidity",
            "wind-speed",
        )
        payloads, metadata = await collect_api_responses(
            {
                "air-temperature": lambda: self.realtime("air-temperature"),
                "rainfall": lambda: self.realtime("rainfall"),
                "relative-humidity": lambda: self.realtime("relative-humidity"),
                "wind-speed": lambda: self.realtime("wind-speed"),
                "lightning": lambda: self.alert("lightning"),
                "flood": lambda: self.alert("flood"),
                "wbgt": lambda: environment.index("wbgt"),
            }
        )
        data = weather_view(
            {metric: payloads.get(metric, {}) for metric in metrics}
        )
        alerts = weather_alerts_view(
            {
                alert_type: payloads.get(alert_type, {})
                for alert_type in ("lightning", "flood")
            }
        )
        data["alerts"] = alerts
        data["readings"].extend(_alert_readings(alerts))
        lightning_count = sum(
            str(alert["id"]).startswith("lightning-") for alert in alerts
        )
        flood_count = sum(str(alert["id"]).startswith("flood-") for alert in alerts)
        data["metrics"].extend(
            [
                {
                    "id": "lightning",
                    "label": "Lightning observations",
                    "value": lightning_count,
                    "status": "neutral",
                },
                {
                    "id": "flood",
                    "label": "Flood alerts",
                    "value": "No alerts" if flood_count == 0 else flood_count,
                    "status": "neutral",
                },
            ]
        )
        wbgt = environment_view({"wbgt": payloads.get("wbgt", {})})
        data["metrics"].extend(wbgt["metrics"])
        data["readings"].extend(wbgt["readings"])
        return ApiResponse(data=data, meta=metadata)


def _alert_readings(alerts: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Convert geolocated alerts into weather reading records.

    Alerts without both coordinates are omitted.

    Args:
        alerts: Normalized weather alert records.

    Returns:
        Reading records for alerts that can be placed on the map.
    """
    return [
        {
            "id": alert["id"],
            "name": alert["title"],
            "latitude": alert["latitude"],
            "longitude": alert["longitude"],
            "metric": (
                "lightning" if str(alert["id"]).startswith("lightning-") else "flood"
            ),
            "unit": "",
            "value": alert["title"],
            "detail": alert.get("detail"),
            "observed_at": alert.get("updated_at"),
        }
        for alert in alerts
        if alert.get("latitude") is not None and alert.get("longitude") is not None
    ]
