"""Weather observation, radar, and forecast endpoints."""

from typing import Literal

from fastapi import APIRouter, HTTPException, Request, status

from backend.contracts import ApiResponse, WeatherRadarData, WeatherRadarResponse
from backend.presenters import (
    environment_view,
    weather_alerts_view,
    weather_radar_view,
    weather_view,
)
from backend.routes._shared import _collect, _service
from backend.services import EnvironmentService, WeatherService

router = APIRouter()


@router.get(
    "/weather/realtime/{metric}",
    tags=["weather"],
)
async def realtime_weather(
    request: Request,
    metric: Literal[
        "air-temperature",
        "rainfall",
        "relative-humidity",
        "wind-speed",
    ],
) -> ApiResponse:
    """Return one realtime weather measurement feed."""
    service: WeatherService = _service(request, "weather")
    return await service.realtime(metric)


@router.get(
    "/weather/radar/70km",
    tags=["weather"],
)
async def weather_radar_70km(request: Request) -> WeatherRadarResponse:
    """Return the latest georeferenced 70 km weather-radar image."""
    service: WeatherService = _service(request, "weather")
    response = await service.radar_70km()
    normalized = weather_radar_view(response.data)
    if normalized is None:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail="Weather radar provider returned an invalid payload",
        )
    return WeatherRadarResponse(
        data=WeatherRadarData.model_validate(normalized),
        meta=response.meta,
    )


@router.get(
    "/weather/forecasts/{period}",
    tags=["weather"],
)
async def weather_forecast(
    request: Request,
    period: Literal["2-hour", "24-hour"],
) -> ApiResponse:
    """Return a short-term weather forecast."""
    service: WeatherService = _service(request, "weather")
    return await service.forecast(period)


@router.get(
    "/weather/realtime",
    tags=["weather"],
)
async def realtime_weather_view(request: Request) -> ApiResponse:
    """Combine sensor readings, WBGT, and weather alerts for the React page."""
    service: WeatherService = _service(request, "weather")
    environment: EnvironmentService = _service(request, "environment")
    metrics = (
        "air-temperature",
        "rainfall",
        "relative-humidity",
        "wind-speed",
    )
    payloads, metadata = await _collect(
        {
            **{
                metric: lambda value=metric: service.realtime(value)
                for metric in metrics
            },
            "lightning": lambda: service.alert("lightning"),
            "flood": lambda: service.alert("flood"),
            "wbgt": lambda: environment.index("wbgt"),
        }
    )
    weather_data = weather_view(
        {metric: payloads.get(metric, {}) for metric in metrics}
    )
    alerts = weather_alerts_view(
        {
            alert_type: payloads.get(alert_type, {})
            for alert_type in ("lightning", "flood")
        }
    )
    weather_data["alerts"] = alerts
    weather_data["readings"].extend(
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
    )
    lightning_count = sum(
        str(alert["id"]).startswith("lightning-") for alert in alerts
    )
    flood_count = sum(str(alert["id"]).startswith("flood-") for alert in alerts)
    weather_data["metrics"].extend(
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
    wbgt_view = environment_view({"wbgt": payloads.get("wbgt", {})})
    weather_data["metrics"].extend(wbgt_view["metrics"])
    weather_data["readings"].extend(wbgt_view["readings"])
    return ApiResponse(data=weather_data, meta=metadata)
