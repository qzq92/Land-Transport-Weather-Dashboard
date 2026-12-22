import { lazy, Suspense, useState } from "react";
import type { DatasetField } from "../../api/schema";
import { FieldSelect } from "./FieldSelect";
import { aggregateRows, type Aggregation, chartFields, type IndexedRow } from "./previewModel";

const DatasetPlot = lazy(() => import("./DatasetPlot"));

const AGGREGATIONS = [
  { value: "count", label: "Count rows" },
  { value: "sum", label: "Sum" },
  { value: "average", label: "Average" },
] as const;

/** Provides compatible chart field and aggregation controls for the filtered preview rows. */
export function DatasetChart({ fields, rows, view }: Readonly<{
  fields: DatasetField[];
  rows: IndexedRow[];
  view: "line" | "bar";
}>) {
  const [groupName, setGroupName] = useState<string | null>(null);
  const [measureName, setMeasureName] = useState<string | null>(null);
  const [aggregation, setAggregation] = useState<Aggregation>("count");
  const groups = chartFields(fields, view);
  const measures = fields.filter(({ kind }) => kind === "number");
  const group = groups.find(({ name }) => name === groupName) ?? (groupName === "" ? undefined : groups[0]);
  const measure = measures.find(({ name }) => name === measureName) ?? (measureName === null ? measures[0] : undefined);
  const series = group ? aggregateRows(rows, group, aggregation, measure, view) : null;
  const operation = AGGREGATIONS.find(({ value }) => value === aggregation)?.label;
  const metric = aggregation === "count" ? "Row count" : `${operation} of ${measure?.label ?? "values"}`;

  if (groups.length === 0) {
    return <p role="status">{view === "line"
      ? "A line chart needs a date or numeric x-axis field. Try a bar chart or table."
      : "No preview fields are available to chart."}</p>;
  }

  return (
    <div className="dataset-view">
      <div className="dataset-view-controls">
        <FieldSelect label="X-axis field" fields={groups} value={group?.name ?? ""} onChange={setGroupName} />
        <label className="dataset-field">
          Aggregation
          <select value={aggregation} onChange={(event) => {
            const option = AGGREGATIONS.find(({ value }) => value === event.target.value);
            if (option) setAggregation(option.value);
          }}>
            {AGGREGATIONS.map(({ value, label }) => (
              <option key={value} value={value} disabled={value !== "count" && measures.length === 0}>
                {label}
              </option>
            ))}
          </select>
        </label>
        {aggregation !== "count" && (
          <FieldSelect label="Numeric measure" fields={measures} value={measure?.name ?? ""} onChange={setMeasureName} />
        )}
      </div>
      {group && series && series.x.length > 0 ? (
        <>
          <p className="dataset-note">
            Aggregated {series.rowCount} of {rows.length} matching preview rows.
            Rows with missing or invalid values for the chosen fields are skipped.
          </p>
          <Suspense fallback={<p role="status">Loading chart…</p>}>
            <DatasetPlot series={series} view={view} group={group.label} metric={metric} />
          </Suspense>
        </>
      ) : <p role="status">No chart values for the current fields and filter.</p>}
    </div>
  );
}
