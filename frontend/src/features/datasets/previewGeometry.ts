import type { FeatureCollection, Geometry, Position } from "geojson";
import type { DatasetField, DatasetGeometry, DatasetRow } from "../../api/schema";
import { type IndexedRow, numericCell, readCell } from "./previewModel";

/** Latitude and longitude field choices compatible with WGS84. */
export interface CoordinateFields {
  latitude: DatasetField[];
  longitude: DatasetField[];
}

const LATITUDE_LIMIT = 90;
const LONGITUDE_LIMIT = 180;
const COORDINATE_NAMES = {
  latitude: ["latitude", "lat", "locationlatitude", "wgs84latitude", "wgs84lat"],
  longitude: ["longitude", "lon", "lng", "long", "locationlongitude", "wgs84longitude", "wgs84lon", "wgs84lng"],
};

function isWithinRange(value: unknown, limit: number): value is number {
  return typeof value === "number" && Number.isFinite(value) && Math.abs(value) <= limit;
}

/**
 * Checks that each axis can be assigned a distinct field.
 * @param fields - Validated field candidates for both geographic axes.
 * @returns Whether the user can choose a coordinate pair.
 * @example
 * ```ts
 * hasCoordinatePair({ latitude: [], longitude: [] }); // false
 * ```
 */
export function hasCoordinatePair(fields: CoordinateFields): boolean {
  return fields.latitude.some((lat) => fields.longitude.some((lon) => lon.name !== lat.name));
}

/**
 * Lists numeric or numeric-text fields with at least one valid coordinate for each axis.
 * @param fields - Declared columns in the preview.
 * @param rows - All preview rows, before any filter is applied.
 * @returns Candidate fields for latitude and longitude respectively.
 * @example
 * ```ts
 * coordinateFields([{ name: "lat", label: "Latitude", kind: "number" }], [{ lat: 1.3 }]);
 * ```
 */
export function coordinateFields(fields: DatasetField[], rows: DatasetRow[]): CoordinateFields {
  const numericFields = fields.filter(({ kind }) => kind === "number" || kind === "string");
  function candidates(limit: number) {
    return numericFields.filter(({ name }) => rows.some(
      (row) => isWithinRange(numericCell(readCell(row, name)), limit),
    ));
  }
  return { latitude: candidates(LATITUDE_LIMIT), longitude: candidates(LONGITUDE_LIMIT) };
}

/**
 * Prefills coordinates only for recognised geographic field names with valid values.
 * @param fields - Validated field candidates for one geographic axis.
 * @param axis - Geographic axis to match.
 * @returns The preferred field name, or an empty string when the user must choose.
 * @example
 * ```ts
 * defaultCoordinate([{ name: "Lat", label: "Latitude", kind: "number" }], "latitude"); // "Lat"
 * ```
 */
export function defaultCoordinate(fields: DatasetField[], axis: keyof CoordinateFields): string {
  return fields.find(({ name }) => COORDINATE_NAMES[axis].includes(
    name.toLowerCase().replace(/[^a-z0-9]/g, ""),
  ))?.name ?? "";
}

function isPosition(value: unknown): value is Position {
  return Array.isArray(value) && value.length >= 2 && value.length <= 3
    && isWithinRange(value[0], LONGITUDE_LIMIT) && isWithinRange(value[1], LATITUDE_LIMIT)
    && (value.length === 2 || Number.isFinite(value[2]));
}

function isPointList(value: unknown, minLength: number): value is Position[] {
  return Array.isArray(value) && value.length >= minLength && value.every(isPosition);
}

function isLine(value: unknown): value is Position[] {
  return isPointList(value, 2);
}

function isRing(value: unknown): value is Position[] {
  if (!isPointList(value, 4)) return false;
  const last = value[value.length - 1];
  return last.length === value[0].length && value[0].every((part, index) => part === last[index]);
}

function isPolygon(value: unknown): value is Position[][] {
  return Array.isArray(value) && value.length > 0 && value.every(isRing);
}

function toGeometry({ type, coordinates }: DatasetGeometry): Geometry | null {
  switch (type) {
    case "Point":
      return isPosition(coordinates) ? { type, coordinates } : null;
    case "MultiPoint":
      return isPointList(coordinates, 1) ? { type, coordinates } : null;
    case "LineString":
      return isLine(coordinates) ? { type, coordinates } : null;
    case "MultiLineString":
      return coordinates.length > 0 && coordinates.every(isLine) ? { type, coordinates } : null;
    case "Polygon":
      return isPolygon(coordinates) ? { type, coordinates } : null;
    case "MultiPolygon":
      return coordinates.length > 0 && coordinates.every(isPolygon) ? { type, coordinates } : null;
    default:
      return null;
  }
}

/**
 * Adapts preview geometries to GeoJSON, preserving polygon rings and matching filtered row indices.
 * @param geometries - WGS84 geometries supplied in the preview.
 * @param rows - Preview rows visible after filtering.
 * @returns Valid features for the visible rows only.
 * @example
 * ```ts
 * nativeFeatures([{ row_index: 0, type: "Point", coordinates: [103.8, 1.3] }], [{ index: 0, cells: {} }]);
 * ```
 */
export function nativeFeatures(geometries: DatasetGeometry[], rows: IndexedRow[]): FeatureCollection {
  const rowIndices = new Set(rows.map(({ index }) => index));
  return {
    type: "FeatureCollection",
    features: geometries.flatMap((entry) => {
      if (!rowIndices.has(entry.row_index)) return [];
      const geometry = toGeometry(entry);
      return geometry ? [{ type: "Feature", geometry, properties: null }] : [];
    }),
  };
}

/**
 * Maps selected coordinates in WGS84 order, omitting rows with missing or invalid values.
 * @param rows - Preview rows visible after filtering.
 * @param latitude - The selected latitude field name.
 * @param longitude - The selected longitude field name.
 * @returns GeoJSON points for rows with valid coordinate pairs.
 * @example
 * ```ts
 * coordinateFeatures([{ index: 0, cells: { lat: 1.3, lon: 103.8 } }], "lat", "lon");
 * ```
 */
export function coordinateFeatures(rows: IndexedRow[], latitude: string, longitude: string): FeatureCollection {
  const features: FeatureCollection["features"] = [];
  if (!latitude || !longitude || latitude === longitude) return { type: "FeatureCollection", features };

  for (const { cells } of rows) {
    const lat = numericCell(readCell(cells, latitude));
    const lon = numericCell(readCell(cells, longitude));
    if (isWithinRange(lat, LATITUDE_LIMIT) && isWithinRange(lon, LONGITUDE_LIMIT)) {
      features.push({ type: "Feature", geometry: { type: "Point", coordinates: [lon, lat] }, properties: null });
    }
  }
  return { type: "FeatureCollection", features };
}
