"""Weather observation, radar, and forecast endpoints."""

from typing import Literal

from fastapi import APIRouter, HTTPException, Request, status

from backend.contracts import ApiResponse, WeatherRadarData, WeatherRadarResponse
from backend.features._shared import _service
from backend.features.environment.service import EnvironmentService
from backend.features.weather.service import WeatherService
from backend.presenters import weather_radar_view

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
    return await service.realtime_view(environment)
