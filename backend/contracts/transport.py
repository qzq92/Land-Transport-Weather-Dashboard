"""Transport-domain data contracts."""

from typing import TypedDict

from pydantic import AliasChoices, BaseModel, ConfigDict, Field


class SpeedCameraLocation(TypedDict):
    """Validated speed-camera type, location, and WGS84 coordinates."""

    type: str
    location: str
    latitude: float
    longitude: float


class TrafficSpeedBand(BaseModel):
    """Validate and normalize one LTA traffic-speed road segment.

    Provider attribute names are accepted on input while snake-case names are
    used in the dashboard API response.

    Examples:
        >>> record = TrafficSpeedBand.model_validate({
        ...     "LinkID": 42, "RoadName": "TEST ROAD", "RoadCategory": 2,
        ...     "SpeedBand": 4, "MinimumSpeed": 30, "MaximumSpeed": 39,
        ...     "StartLon": 103.8, "StartLat": 1.3,
        ...     "EndLon": 103.81, "EndLat": 1.31,
        ... })
        >>> record.speed_band
        4
    """

    model_config = ConfigDict(extra="ignore", populate_by_name=True)

    link_id: str | int = Field(validation_alias=AliasChoices("LinkID", "link_id"))
    road_name: str = Field(
        min_length=1,
        max_length=120,
        validation_alias=AliasChoices("RoadName", "road_name"),
    )
    road_category: int = Field(
        ge=1,
        le=8,
        validation_alias=AliasChoices("RoadCategory", "road_category"),
    )
    speed_band: int = Field(
        ge=1,
        le=8,
        validation_alias=AliasChoices("SpeedBand", "speed_band"),
    )
    minimum_speed: int = Field(
        ge=0,
        validation_alias=AliasChoices("MinimumSpeed", "minimum_speed"),
    )
    maximum_speed: int = Field(
        ge=0,
        validation_alias=AliasChoices("MaximumSpeed", "maximum_speed"),
    )
    start_lon: float = Field(
        ge=-180,
        le=180,
        validation_alias=AliasChoices("StartLon", "start_lon"),
    )
    start_lat: float = Field(
        ge=-90,
        le=90,
        validation_alias=AliasChoices("StartLat", "start_lat"),
    )
    end_lon: float = Field(
        ge=-180,
        le=180,
        validation_alias=AliasChoices("EndLon", "end_lon"),
    )
    end_lat: float = Field(
        ge=-90,
        le=90,
        validation_alias=AliasChoices("EndLat", "end_lat"),
    )
