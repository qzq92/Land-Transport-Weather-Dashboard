import type { DatasetField, DatasetRow, DatasetView } from "../../api/schema";

/** Retains the original row index so filters can be shared with the geometry layer. */
export interface IndexedRow {
  index: number;
  cells: DatasetRow;
}

/** Chart aggregations available for preview rows. */
export type Aggregation = "count" | "sum" | "average";

/** A chart's ordered axis buckets and aligned aggregate values. */
export interface ChartSeries {
  x: (number | string)[];
  y: number[];
  axisType: "category" | "date" | "linear";
  rowCount: number;
}

const DECIMAL = /^[+-]?(?:\d+(?:\.\d*)?|\.\d+)(?:e[+-]?\d+)?$/i;

/**
 * Reads a declared preview cell without interpreting prototype properties as data.
 * @param row - A preview row.
 * @param field - The name of a field in the preview.
 * @returns The cell value, or null if absent.
 * @example
 * ```ts
 * readCell({ places: 4 }, "places"); // 4
 * ```
 */
export function readCell(row: DatasetRow, field: string) {
  return Object.hasOwn(row, field) ? row[field] ?? null : null;
}

/**
 * Parses a finite JSON number or decimal string without coercing blanks or booleans.
 * @param value - A dataset cell, or undefined when no field was chosen.
 * @returns A finite number, or null if unparseable.
 * @example
 * ```ts
 * numericCell("103.82"); // 103.82
 * ```
 */
export function numericCell(value: DatasetRow[string] | undefined): number | null {
  if (typeof value !== "number" && (typeof value !== "string" || !DECIMAL.test(value.trim()))) {
    return null;
  }
  const number = Number(value);
  return Number.isFinite(number) ? number : null;
}

/**
 * Filters preview rows while preserving their original geometry indices.
 * @param rows - All rows in the bounded preview.
 * @param fields - Declared columns to search.
 * @param text - Search text or the selected field's exact value.
 * @param field - Selected field; numeric, date, and boolean matches use its type.
 * @returns Matching rows with their original indices.
 * @example
 * ```ts
 * filterRows([{ name: "Bedok" }], [{ name: "name", label: "Name", kind: "string" }], "bed");
 * ```
 */
export function filterRows(
  rows: DatasetRow[], fields: DatasetField[], text: string, field?: DatasetField,
): IndexedRow[] {
  const needle = text.trim().toLowerCase();
  const indexed = rows.map((cells, index) => ({ index, cells }));
  if (!needle) return indexed;
  if (field) {
    return indexed.filter(({ cells }) => matchesField(readCell(cells, field.name), field.kind, needle));
  }
  return indexed.filter(({ cells }) => fields.some(({ name }) =>
    matchesField(readCell(cells, name), "string", needle),
  ));
}

function matchesField(value: DatasetRow[string], kind: DatasetField["kind"], needle: string) {
  if (value === null) return false;
  switch (kind) {
    case "number": {
      const expected = numericCell(needle);
      return expected !== null && numericCell(value) === expected;
    }
    case "date":
      return typeof value === "string" && Number.isFinite(Date.parse(value)) &&
        value.slice(0, 10) === needle;
    case "boolean":
      return typeof value === "boolean" && String(value) === needle;
    case "string":
      return String(value).toLowerCase().includes(needle);
  }
}

/**
 * Selects compatible grouping fields for the requested chart.
 * @param fields - Declared columns in the preview.
 * @param view - Either a bar or line chart.
 * @returns Any field for bars, or date and number fields for lines.
 * @example
 * ```ts
 * chartFields([{ name: "year", label: "Year", kind: "number" }], "line");
 * ```
 */
export function chartFields(fields: DatasetField[], view: Extract<DatasetView, "bar" | "line">) {
  return view === "bar" ? fields : fields.filter(({ kind }) => kind === "date" || kind === "number");
}

function axisValue(value: DatasetRow[string], field: DatasetField, axis: ChartSeries["axisType"]) {
  if (value === null || (typeof value === "string" && !value.trim())) return null;
  if (field.kind === "number") {
    const number = numericCell(value);
    return axis === "linear" || number === null ? number : String(number);
  }
  if (field.kind === "date") {
    const time = typeof value === "string" ? Date.parse(value) : NaN;
    if (!Number.isFinite(time)) return null;
    return axis === "date" ? time : new Date(time).toISOString();
  }
  if (field.kind === "boolean" && typeof value !== "boolean") return null;
  return String(value);
}

/**
 * Groups filtered preview rows by a compatible axis field and skips missing or invalid values.
 * @param rows - Filtered preview rows.
 * @param group - Field providing the chart's horizontal axis.
 * @param aggregation - How rows in a group are combined.
 * @param measure - Numeric field used for sums and averages.
 * @param view - Chart variant; lines sort by time or numeric x.
 * @returns Plot-ready buckets, aligned values and the number of usable preview rows.
 * @example
 * ```ts
 * aggregateRows(
 *   [{ index: 0, cells: { year: 2025 } }],
 *   { name: "year", label: "Year", kind: "number" },
 *   "count", undefined, "line",
 * );
 * ```
 */
export function aggregateRows(
  rows: IndexedRow[],
  group: DatasetField,
  aggregation: Aggregation,
  measure: DatasetField | undefined,
  view: "bar" | "line",
): ChartSeries {
  const axisType = view === "bar" ? "category" : group.kind === "date" ? "date" : "linear";
  const buckets = new Map<number | string, { value: number; count: number }>();
  const measureName = measure?.kind === "number" ? measure.name : null;
  for (const { cells } of rows) {
    const key = axisValue(readCell(cells, group.name), group, axisType);
    const value = aggregation === "count" ? 1 : numericCell(
      measureName === null ? null : readCell(cells, measureName),
    );
    if (key === null || value === null) continue;

    const bucket = buckets.get(key) ?? { value: 0, count: 0 };
    bucket.count += 1;
    bucket.value = aggregation === "average"
      ? bucket.value * ((bucket.count - 1) / bucket.count) + value / bucket.count
      : bucket.value + value;
    buckets.set(key, bucket);
  }

  const entries = [...buckets].filter(([, { value }]) => Number.isFinite(value));
  if (axisType !== "category") entries.sort(([a], [b]) => Number(a) - Number(b));
  return {
    x: entries.map(([key]) => axisType === "date" ? new Date(Number(key)).toISOString() : key),
    y: entries.map(([, { value }]) => value),
    axisType,
    rowCount: entries.reduce((total, [, { count }]) => total + count, 0),
  };
}
