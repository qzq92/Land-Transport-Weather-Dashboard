"""Shared API response and validation models."""

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

CacheState = Literal[
    "hit",
    "miss",
    "bypass",
    "degraded",
    "stale-if-error",
    "stale-while-locked",
]


class CacheMetadata(BaseModel):
    """Metadata describing how a response was produced."""

    model_config = ConfigDict(extra="forbid")

    state: CacheState
    key: str
    fetched_at: datetime
    age_seconds: float = Field(ge=0)
    stale: bool = False
    redis_degraded: bool = False


class ApiResponse(BaseModel):
    """Stable envelope used by all provider-backed endpoints."""

    model_config = ConfigDict(extra="forbid")

    data: Any
    meta: CacheMetadata


class HealthComponent(BaseModel):
    """Status of one dependency used by readiness checks."""

    status: Literal["up", "down", "disabled", "degraded"]
    detail: str | None = None


class HealthResponse(BaseModel):
    """Health probe response."""

    status: Literal["ok", "not_ready"]
    components: dict[str, HealthComponent] = Field(default_factory=dict)


class DashboardResponse(BaseModel):
    """Partial-success dashboard aggregate."""

    model_config = ConfigDict(extra="forbid")

    data: dict[str, Any]
    errors: dict[str, str] = Field(default_factory=dict)
    generated_at: datetime


class AssistantChatRequest(BaseModel):
    """Request contract reserved for the future assistant implementation."""

    message: str = Field(min_length=1, max_length=4000)
    context: dict[str, Any] | None = None


class RadarCoordinate(BaseModel):
    """Longitude and latitude from the weather-radar projection."""

    model_config = ConfigDict(extra="forbid")

    longitude: float
    latitude: float


class RadarBoundary(BaseModel):
    """Geographic bounds used to position a radar image."""

    model_config = ConfigDict(extra="forbid")

    upper_left: RadarCoordinate
    lower_right: RadarCoordinate
    crs: Literal["EPSG:4326"]


class WeatherRadarData(BaseModel):
    """Normalized metadata for the latest 70 km weather-radar image."""

    model_config = ConfigDict(extra="forbid")

    image_url: str
    timestamp: datetime
    updated_at: datetime
    expires_at: datetime
    range: Literal["70km"]
    format: Literal["png"]
    projection: str
    centre: RadarCoordinate
    boundary: RadarBoundary


class WeatherRadarResponse(BaseModel):
    """API envelope for a normalized weather-radar image."""

    model_config = ConfigDict(extra="forbid")

    data: WeatherRadarData
    meta: CacheMetadata
