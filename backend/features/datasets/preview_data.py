"""Normalize table values and validate GeoJSON for bounded dataset previews."""

import math
import re
from datetime import datetime
from typing import Any, Literal, cast

from backend.features.datasets.models import (
    DatasetField,
    DatasetGeometry,
    DatasetPreview,
    DatasetSummary,
    JsonScalar,
)

_FEATURE_LIMIT = 200
_VERTEX_LIMIT = 20_000
_GEOMETRY_SHAPES = {
    "Point": (),
    "MultiPoint": (1,),
    "LineString": (2,),
    "MultiLineString": (1, 2),
    "Polygon": (1, 4),
    "MultiPolygon": (1, 1, 4),
}
_DATE_PREFIX = re.compile(r"^\d{4}-\d{2}-\d{2}(?:$|[T ])", re.ASCII)
_NUMBER_TYPES = {
    "bigint",
    "decimal",
    "double precision",
    "float",
    "float4",
    "float8",
    "int",
    "int2",
    "int4",
    "int8",
    "integer",
    "number",
    "numeric",
    "real",
    "smallint",
}
_DATE_TYPES = {
    "date",
    "datetime",
    "timestamp",
    "timestamptz",
    "timestamp with time zone",
    "timestamp without time zone",
}
_LATITUDE_FIELDS = ("latitude", "lat", "location_latitude")
_LONGITUDE_FIELDS = ("longitude", "lon", "lng", "long", "location_longitude")
FieldKind = Literal["string", "number", "date", "boolean"]
GeometryKind = Literal[
    "Point", "MultiPoint", "LineString", "MultiLineString", "Polygon", "MultiPolygon"
]


class PreviewUnavailable(Exception):
    """Signal that only the official source link can be shown for a preview.

    Examples:
        >>> raise PreviewUnavailable("The selected file is too large.", oversized=True)
    """

    def __init__(self, message: str, *, oversized: bool = False) -> None:
        """Store a user-facing reason and whether a preview limit was exceeded.

        Args:
            message: Safe description without provider credentials or payloads.
            oversized: Whether the dataset exceeded a preview size limit.

        Returns:
            None.

        Examples:
            >>> error = PreviewUnavailable("No sample is available.")
        """
        super().__init__(message)
        self.oversized = oversized


def csv_preview(dataset: DatasetSummary, payload: Any, limit: int) -> DatasetPreview:
    """Normalize a datastore search result using its declared field types.

    Args:
        dataset: Metadata of the selected CSV dataset.
        payload: Official datastore search response.
        limit: Maximum number of records to expose.

    Returns:
        Typed scalar rows, optional WGS84 points, and coverage information.

    Raises:
        PreviewUnavailable: If the provider has no usable tabular result.

    Examples:
        >>> sample = csv_preview(dataset, {"result": {"records": [], "fields": []}}, 200)
    """
    result = payload.get("result") if isinstance(payload, dict) else None
    if not isinstance(result, dict) or payload.get("success") is False:
        raise PreviewUnavailable(
            "A table preview is unavailable. Open the official dataset."
        )
    records, upstream_fields = result.get("records"), result.get("fields")
    if not isinstance(records, list) or not isinstance(upstream_fields, list):
        raise PreviewUnavailable("The official dataset did not return a usable table.")
    rows = [_scalar_row(row) for row in records[:limit] if isinstance(row, dict)]
    fields = _csv_fields(upstream_fields, rows)
    for row in rows:
        for field in fields:
            if field.name in row:
                row[field.name] = _typed_value(row[field.name], field.kind)
    total = result.get("total")
    total = total if type(total) is int and total >= 0 else None
    truncated = len(records) > limit or (total is not None and total > len(rows))
    return DatasetPreview(
        dataset=dataset,
        fields=fields,
        rows=rows,
        geometries=_table_points(fields, rows),
        total_rows=total,
        truncated=truncated,
    )


def geojson_preview(dataset: DatasetSummary, payload: Any) -> DatasetPreview:
    """Normalize a FeatureCollection and cap its rendered coordinates.

    Args:
        dataset: Metadata of the selected GeoJSON dataset.
        payload: Decoded JSON from the selected official storage object.

    Returns:
        Scalar properties and valid geometries linked by zero-based row index.

    Raises:
        PreviewUnavailable: If the document is malformed or too complex.

    Examples:
        >>> sample = geojson_preview(dataset, {"type": "FeatureCollection", "features": []})
    """
    features = payload.get("features") if isinstance(payload, dict) else None
    if not isinstance(features, list) or payload.get("type") != "FeatureCollection":
        raise PreviewUnavailable(
            "The official dataset did not return a GeoJSON feature collection."
        )
    rows: list[dict[str, JsonScalar]] = []
    geometries: list[DatasetGeometry] = []
    remaining = _VERTEX_LIMIT
    for feature in features[:_FEATURE_LIMIT]:
        if not isinstance(feature, dict) or feature.get("type") != "Feature":
            continue
        geometry, remaining = _geometry(feature.get("geometry"), len(rows), remaining)
        rows.append(_scalar_row(feature.get("properties")))
        if geometry is not None:
            geometries.append(geometry)
    truncated = len(features) > _FEATURE_LIMIT
    return DatasetPreview(
        dataset=dataset,
        fields=_infer_fields(rows),
        rows=rows,
        geometries=geometries,
        total_rows=len(features),
        truncated=truncated,
        message=(
            "Only the first features are shown. Open the official dataset for all features."
            if truncated
            else None
        ),
    )


def _scalar_row(row: Any) -> dict[str, JsonScalar]:
    """Keep JSON scalars only and replace non-finite numeric values with null."""
    if not isinstance(row, dict):
        return {}
    return {key: _scalar(value) for key, value in row.items() if isinstance(key, str)}


def _scalar(value: Any) -> JsonScalar:
    if value is None or isinstance(value, (str, bool, int)):
        return value
    if isinstance(value, float) and math.isfinite(value):
        return value
    return None


def _csv_fields(
    specifications: list[Any], rows: list[dict[str, JsonScalar]]
) -> list[DatasetField]:
    """Prefer the provider's datastore types; infer any unlisted columns."""
    fields: dict[str, DatasetField] = {}
    for item in specifications:
        name = item.get("id") if isinstance(item, dict) else None
        if isinstance(name, str) and name:
            fields[name] = DatasetField(
                name=name, label=name, kind=_column_kind(item.get("type"))
            )
    for field in _infer_fields(rows):
        fields.setdefault(field.name, field)
    return list(fields.values())


def _column_kind(value: Any) -> FieldKind:
    dtype = value.casefold() if isinstance(value, str) else ""
    if dtype in _NUMBER_TYPES:
        return "number"
    if dtype in _DATE_TYPES:
        return "date"
    return "boolean" if dtype in {"bool", "boolean"} else "string"


def _typed_value(value: JsonScalar, kind: FieldKind) -> JsonScalar:
    """Convert provider CSV strings only when the declared type supports it."""
    if not isinstance(value, str):
        return value
    if kind == "number":
        number = _numeric(value)
        return value if number is None else number
    if kind == "boolean":
        candidate = value.strip().casefold()
        if candidate in {"true", "t", "1"}:
            return True
        if candidate in {"false", "f", "0"}:
            return False
    return value


def _numeric(value: JsonScalar) -> int | float | None:
    """Parse finite numeric cells without changing identifiers in text columns."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value
    try:
        result = float(value)
    except (ValueError, OverflowError):
        return None
    return result if math.isfinite(result) else None


def _infer_fields(rows: list[dict[str, JsonScalar]]) -> list[DatasetField]:
    """Infer homogeneous scalar fields without allowing nulls to skew types."""
    kinds: dict[str, set[FieldKind]] = {}
    for row in rows:
        for name, value in row.items():
            observed = kinds.setdefault(name, set())
            if value is not None:
                observed.add(_value_kind(value))
    return [
        DatasetField(
            name=name,
            label=name,
            kind=next(iter(values)) if len(values) == 1 else "string",
        )
        for name, values in kinds.items()
    ]


def _value_kind(value: str | float | bool) -> FieldKind:
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)):
        return "number"
    if _DATE_PREFIX.match(value):
        try:
            datetime.fromisoformat(value)
            return "date"
        except ValueError:
            return "string"
    return "string"


def _table_points(
    fields: list[DatasetField], rows: list[dict[str, JsonScalar]]
) -> list[DatasetGeometry]:
    """Map only table columns explicitly named as latitude and longitude."""
    names = {field.name.casefold(): field.name for field in fields}
    lat = next((names[key] for key in _LATITUDE_FIELDS if key in names), None)
    lon = next((names[key] for key in _LONGITUDE_FIELDS if key in names), None)
    if lat is None or lon is None:
        return []
    geometries = []
    for index, row in enumerate(rows):
        position = _position([_numeric(row.get(lon)), _numeric(row.get(lat))])
        if position is not None:
            geometries.append(
                DatasetGeometry(row_index=index, type="Point", coordinates=position)
            )
    return geometries


def _geometry(
    value: Any, index: int, remaining: int
) -> tuple[DatasetGeometry | None, int]:
    """Accept only supported geometry types and valid WGS84 coordinates."""
    if not isinstance(value, dict) or not isinstance(value.get("type"), str):
        return None, remaining
    kind = value["type"]
    shape = _GEOMETRY_SHAPES.get(kind)
    if shape is None:
        return None, remaining
    coordinates, left = _coordinates(value.get("coordinates"), shape, remaining)
    if coordinates is None:
        return None, left
    return DatasetGeometry(
        row_index=index, type=cast(GeometryKind, kind), coordinates=coordinates
    ), left


def _coordinates(
    value: Any, shape: tuple[int, ...], remaining: int
) -> tuple[list[Any] | None, int]:
    """Validate nested geometry shapes and enforce the aggregate vertex cap."""
    if not shape:
        position = _position(value)
        if position is None:
            return None, remaining
        if remaining <= 0:
            raise PreviewUnavailable(
                "The GeoJSON has too many vertices to preview.", oversized=True
            )
        return position, remaining - 1
    minimum, *children = shape
    if not isinstance(value, list) or len(value) < minimum:
        return None, remaining
    positions = []
    for item in value:
        result, remaining = _coordinates(item, tuple(children), remaining)
        if result is None:
            return None, remaining
        positions.append(result)
    if minimum == 4 and positions[0] != positions[-1]:
        return None, remaining
    return positions, remaining


def _position(value: Any) -> list[float] | None:
    """Validate longitude and latitude before converting them to finite floats."""
    if not isinstance(value, list) or len(value) < 2:
        return None
    lon, lat = value[:2]
    if (
        type(lon) not in (int, float)
        or not -180 <= lon <= 180
        or type(lat) not in (int, float)
        or not -90 <= lat <= 90
    ):
        return None
    return [float(lon), float(lat)]
