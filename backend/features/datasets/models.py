"""Response contracts for catalog results and bounded dataset previews."""

from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

DATASET_ID_PATTERN = r"^d_[0-9a-f]{32}$"
JsonScalar = str | int | float | bool | None
DatasetView = Literal["map", "bar", "line", "table"]


class DatasetAssistantStatus(BaseModel):
    """Expose whether hosted classification is configured to run.

    Examples:
        >>> DatasetAssistantStatus(enabled=False).model_dump()
        {'enabled': False}
    """

    model_config = ConfigDict(extra="forbid")

    enabled: bool


class DatasetSearchRequest(BaseModel):
    """Choose keyword search or explicitly opt in to hosted interpretation."""

    model_config = ConfigDict(extra="forbid")

    query: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=2, max_length=200)
    ]
    mode: Literal["keyword", "assisted"] = "keyword"
    page: int = Field(default=1, ge=1)


class DatasetSummary(BaseModel):
    """Identify a catalog entry without returning any of its records."""

    dataset_id: str
    title: str
    agency: str | None = None
    format: str
    updated_at: str | None = None
    source_url: str
    live_url: str | None = None


class CatalogResults(BaseModel):
    """A bounded batch of catalog matches and a continuation when available."""

    results: list[DatasetSummary] = Field(default_factory=list)
    next_page: int | None = None


class DatasetSearchResponse(CatalogResults):
    """Catalog matches or a terminal assistant response with a reason."""

    status: Literal["ok", "out_of_scope", "unsupported_source", "assistant_unavailable"]
    view: DatasetView | None = None
    message: str | None = None


class DatasetField(BaseModel):
    """A named preview field and its type for charts, filters, and tables."""

    name: str
    label: str
    kind: Literal["string", "number", "date", "boolean"]


class DatasetGeometry(BaseModel):
    """Validated WGS84 GeoJSON coordinates linked to a preview row."""

    row_index: int = Field(ge=0)
    type: Literal[
        "Point",
        "MultiPoint",
        "LineString",
        "MultiLineString",
        "Polygon",
        "MultiPolygon",
    ]
    coordinates: list[Any]


class DatasetPreview(BaseModel):
    """The data and coverage information returned for one selected dataset."""

    dataset: DatasetSummary
    fields: list[DatasetField] = Field(default_factory=list)
    rows: list[dict[str, JsonScalar]] = Field(default_factory=list)
    geometries: list[DatasetGeometry] = Field(default_factory=list)
    total_rows: int | None = None
    truncated: bool = False
    message: str | None = None
