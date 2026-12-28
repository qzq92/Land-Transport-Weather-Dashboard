"""Weather observation, radar, and forecast endpoints."""

from typing import Literal

from fastapi import APIRouter, HTTPException, Request, status

from backend.contracts import (
    ApiResponse,
    WeatherForecastBundleResponse,
    WeatherForecastPeriod,
    WeatherRadarData,
    WeatherRadarResponse,
)
from backend.features.environment.service import EnvironmentService
from backend.features.shared.dependencies import _service
from backend.features.weather.presenters import weather_radar_view
from backend.features.weather.service import WeatherService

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
    """Return one realtime weather measurement feed.

    Supported measurements are air temperature, rainfall, relative humidity,
    and wind speed.

    Args:
        request: FastAPI request used to access the weather service.
        metric: Realtime weather measurement to retrieve.

    Returns:
        The selected realtime weather feed.

    Examples:
        GET /weather/realtime/rainfall
    """
    service: WeatherService = _service(request, "weather")
    return await service.realtime(metric)


@router.get(
    "/weather/radar/70km",
    tags=["weather"],
)
async def weather_radar_70km(request: Request) -> WeatherRadarResponse:
    """Return the latest georeferenced 70 km weather-radar image.

    The provider payload is normalized before it is returned.

    Args:
        request: FastAPI request used to access the weather service.

    Returns:
        The normalized weather-radar response.

    Raises:
        HTTPException: If the provider payload cannot be normalized.

    Examples:
        GET /weather/radar/70km
    """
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
    period: WeatherForecastPeriod,
) -> ApiResponse:
    """Return a weather forecast for the requested period.

    Supported periods are 2-hour, 24-hour, and 4-day forecasts.

    Args:
        request: FastAPI request used to access the weather service.
        period: Forecast period to retrieve.

    Returns:
        The selected weather forecast.

    Examples:
        GET /weather/forecasts/2-hour
    """
    service: WeatherService = _service(request, "weather")
    return await service.forecast(period)


@router.get(
    "/weather/forecasts",
    tags=["weather"],
)
async def weather_forecasts(request: Request) -> WeatherForecastBundleResponse:
    """Return all supported weather forecasts in one partial-success response.

    Args:
        request: FastAPI request used to access the weather service.

    Returns:
        Forecast payloads and cache metadata keyed by period, provider errors,
        and the bundle generation time.

    Examples:
        GET /weather/forecasts
    """
    service: WeatherService = _service(request, "weather")
    return await service.forecasts()


@router.get(
    "/weather/realtime",
    tags=["weather"],
)
async def realtime_weather_view(request: Request) -> ApiResponse:
    """Combine sensor readings, WBGT, and weather alerts for the weather view.

    The route obtains both weather and environment services to build the
    combined response.

    Args:
        request: FastAPI request used to access the weather and environment
            services.

    Returns:
        Combined realtime weather data for the page.

    Examples:
        GET /weather/realtime
    """
    service: WeatherService = _service(request, "weather")
    environment: EnvironmentService = _service(request, "environment")
    return await service.realtime_view(environment)
