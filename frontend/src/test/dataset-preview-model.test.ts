import { describe, expect, it } from "vitest";
import type { DatasetField, DatasetGeometry } from "../api/schema";
import { coordinateFeatures, coordinateFields, nativeFeatures } from "../features/datasets/previewGeometry";
import { aggregateRows, filterRows, numericCell } from "../features/datasets/previewModel";

const date: DatasetField = { name: "date", label: "Date", kind: "date" };
const amount: DatasetField = { name: "amount", label: "Amount", kind: "number" };
const wgs84Point = [103.8, 1.3];
const line = [wgs84Point, [103.9, 1.4]];
const exterior = [wgs84Point, [103.9, 1.3], [103.9, 1.4], [103.8, 1.4], wgs84Point];
const hole = [[103.81, 1.31], [103.89, 1.31], [103.89, 1.39], [103.81, 1.31]];

describe("dataset chart data", () => {
  it("uses a chronological x-axis, counts rows, and sums and averages only valid numeric cells", () => {
    const rows = filterRows([
      { date: "2025-02-01", amount: "20" },
      { date: "2025-01-01", amount: 10 },
      { date: "2025-02-01", amount: 30 },
      { date: "2025-01-01", amount: null },
      { date: "invalid date", amount: 100 },
    ], [], "");

    expect(aggregateRows(rows, date, "count", undefined, "line")).toEqual({
      x: ["2025-01-01T00:00:00.000Z", "2025-02-01T00:00:00.000Z"],
      y: [2, 2],
      axisType: "date",
      rowCount: 4,
    });
    expect(aggregateRows(rows, date, "sum", amount, "line")).toMatchObject({ y: [10, 50], rowCount: 3 });
    expect(aggregateRows(rows, date, "average", amount, "line")).toMatchObject({ y: [10, 25], rowCount: 3 });
    expect(aggregateRows(rows, date, "sum", date, "bar").y).toEqual([]);
  });

  it("does not interpret missing, boolean, or nondecimal cells as numbers", () => {
    expect([undefined, null, "", " ", "0x12", "Infinity", true].map(numericCell)).toEqual(Array(7).fill(null));
    expect(numericCell("1.2e2")).toBe(120);
    expect(numericCell(0)).toBe(0);
  });
});

describe("typed dataset filters", () => {
  it("matches exact numeric, calendar-date, and boolean values without changing row indices", () => {
    const active: DatasetField = { name: "active", label: "Active", kind: "boolean" };
    const fields = [amount, date, active];
    const rows = [
      { amount: 10, date: "2025-01-02T18:45:00+08:00", active: true },
      { amount: 100, date: "2025-01-20", active: false },
      { amount: null, date: null, active: null },
    ];

    expect(filterRows(rows, fields, "10.0", amount).map(({ index }) => index)).toEqual([0]);
    expect(filterRows(rows, fields, "2025-01-02", date).map(({ index }) => index)).toEqual([0]);
    expect(filterRows(rows, fields, "false", active).map(({ index }) => index)).toEqual([1]);
    expect(filterRows(rows, fields, "10").map(({ index }) => index)).toEqual([0, 1]);
  });
});

describe("dataset preview geometry", () => {
  it("retains the WGS84 GeoJSON shapes, holes, and original row linkage after filtering", () => {
    const rows = filterRows(
      [{ district: "Bedok" }, { district: "Clementi" }],
      [{ name: "district", label: "District", kind: "string" }],
      "CLEM",
    );
    const geometries: DatasetGeometry[] = [
      { row_index: 1, type: "Point", coordinates: wgs84Point },
      { row_index: 1, type: "MultiPoint", coordinates: line },
      { row_index: 1, type: "LineString", coordinates: line },
      { row_index: 1, type: "MultiLineString", coordinates: [line] },
      { row_index: 1, type: "Polygon", coordinates: [exterior, hole] },
      { row_index: 1, type: "MultiPolygon", coordinates: [[exterior, hole], [exterior]] },
    ];
    const collection = nativeFeatures([
      ...geometries,
      { row_index: 0, type: "Point", coordinates: wgs84Point },
      { row_index: 1, type: "Point", coordinates: [1.3, 103.8] },
      { row_index: 1, type: "Polygon", coordinates: [[...exterior.slice(0, -1)]] },
      { row_index: 1, type: "MultiLineString", coordinates: [[wgs84Point]] },
    ], rows);

    expect(collection.features.map(({ geometry }) => geometry)).toEqual(
      geometries.map(({ type, coordinates }) => ({ type, coordinates })),
    );
  });

  it("offers only eligible coordinate fields and validates each selected pair", () => {
    const fields: DatasetField[] = [
      { name: "lat", label: "Latitude", kind: "number" },
      { name: "lon", label: "Longitude", kind: "string" },
      { name: "over", label: "Outside range", kind: "number" },
      { name: "flag", label: "Flag", kind: "boolean" },
    ];
    const rows = [
      { lat: 1.3, lon: "103.8", over: 181, flag: true },
      { lat: 1.3, lon: "", over: 181, flag: false },
      { lat: 93, lon: "160", over: 181, flag: false },
      { lat: 0, lon: 0, over: 181, flag: true },
    ];
    const candidates = coordinateFields(fields, rows.slice(0, 3));
    expect(candidates.latitude.map(({ name }) => name)).toEqual(["lat"]);
    expect(candidates.longitude.map(({ name }) => name)).toEqual(["lat", "lon"]);
    expect(coordinateFeatures(filterRows(rows, [], ""), "lat", "lon").features.map(({ geometry }) => geometry)).toEqual([
      { type: "Point", coordinates: wgs84Point },
      { type: "Point", coordinates: [0, 0] },
    ]);
    expect(coordinateFeatures(filterRows(rows, [], ""), "lat", "lat").features).toEqual([]);
  });
});
