import { useMemo, useState } from "react";
import { useDatasetPreview } from "../../api/queries";
import type { DatasetPreview, DatasetSummary, DatasetView } from "../../api/schema";
import { DataPanel } from "../../components/DataPanel";
import { DatasetChart } from "./DatasetChart";
import { DatasetMap } from "./DatasetMap";
import { DatasetMetadata } from "./DatasetMetadata";
import { FieldSelect } from "./FieldSelect";
import { PreviewFilterValue } from "./PreviewFilterValue";
import { coordinateFields, hasCoordinatePair, nativeFeatures } from "./previewGeometry";
import { chartFields, filterRows, readCell } from "./previewModel";

const VIEWS = [
  { value: "table", label: "Table" },
  { value: "map", label: "Map" },
  { value: "bar", label: "Bar chart" },
  { value: "line", label: "Line chart" },
] as const;

/** Loads and visualises the dataset explicitly chosen from the catalog results. */
export function DatasetWorkspace({ selection, suggestion }: Readonly<{
  selection: DatasetSummary | null;
  suggestion: DatasetView | null;
}>) {
  const preview = useDatasetPreview(selection?.dataset_id ?? null);
  const dataset = preview.data?.dataset ?? selection;

  return (
    <DataPanel title="Visualisation dashboard" eyebrow="Selected dataset" className="dataset-visualisation-panel">
      {dataset ? (
        <div className="dataset-view">
          <h3>{dataset.title}</h3>
          <DatasetMetadata dataset={dataset} />
          {preview.data ? (
            <PreviewViews key={dataset.dataset_id} preview={preview.data} suggestion={suggestion} />
          ) : preview.isError ? (
            <>
              <p role="alert">Could not load this dataset preview. Try again or open its source link.</p>
              <button type="button" onClick={() => void preview.refetch()}>Retry preview</button>
            </>
          ) : <p role="status">Loading dataset preview…</p>}
        </div>
      ) : <p>Select a search result to load its preview and choose a map, chart or table.</p>}
    </DataPanel>
  );
}

function PreviewViews({ preview, suggestion }: Readonly<{ preview: DatasetPreview; suggestion: DatasetView | null }>) {
  const { fields, rows, geometries, message } = preview;
  const [fieldName, setFieldName] = useState("");
  const [text, setText] = useState("");
  const [chosenView, setChosenView] = useState<DatasetView | null>(null);
  const coordinates = useMemo(() => coordinateFields(fields, rows), [fields, rows]);
  const hasGeometry = useMemo(
    () => nativeFeatures(geometries, filterRows(rows, [], "")).features.length > 0,
    [geometries, rows],
  );
  const filterField = fields.find(({ name }) => name === fieldName);
  const visibleRows = useMemo(
    () => filterRows(rows, fields, text, filterField),
    [fields, filterField, rows, text],
  );
  const availableViews = {
    table: fields.length > 0,
    map: hasGeometry || hasCoordinatePair(coordinates),
    bar: fields.length > 0,
    line: chartFields(fields, "line").length > 0,
  };
  const view = chosenView ?? (suggestion && availableViews[suggestion]
    ? suggestion : hasGeometry ? "map" : "table");

  return (
    <>
      <PreviewCoverage preview={preview} />
      {message && <p className="dataset-note">{message}</p>}
      {rows.length === 0 ? (
        <p role="status">No preview rows are available. The dataset may be empty or its format may not be supported.</p>
      ) : (
        <>
          <div className="dataset-view-controls" role="group" aria-label="Filter preview rows in all views">
            <FieldSelect
              label="Filter field"
              fields={fields}
              value={fieldName}
              onChange={(name) => {
                setFieldName(name);
                setText("");
              }}
              emptyLabel="All fields"
            />
            <PreviewFilterValue field={filterField} value={text} onChange={setText} />
          </div>
          <p className="dataset-note" role="status">{visibleRows.length} of {rows.length} preview rows match.</p>
          <div className="dataset-view-controls" role="group" aria-label="Visualisation view">
            {VIEWS.map(({ value, label }) => (
              <button key={value} type="button" aria-pressed={view === value} onClick={() => setChosenView(value)}>
                {label}
              </button>
            ))}
          </div>
          {view === "table" && <PreviewTable fields={fields} rows={visibleRows} />}
          {view === "map" && <DatasetMap coordinates={coordinates} geometries={geometries} hasGeometry={hasGeometry} rows={visibleRows} />}
          {(view === "bar" || view === "line") && <DatasetChart fields={fields} rows={visibleRows} view={view} />}
        </>
      )}
    </>
  );
}

function PreviewCoverage({ preview }: Readonly<{ preview: DatasetPreview }>) {
  const { rows, total_rows: total, truncated } = preview;
  const incomplete = truncated || (total !== null && total > rows.length);
  return (
    <p className="dataset-note">
      <strong>Preview only.</strong>{" "}
      {total === null ? `${rows.length} preview rows; dataset total is unknown.` : `${rows.length} of ${total} dataset rows.`}{" "}
      {incomplete && "This preview is incomplete."} All views use only the rows loaded here.
    </p>
  );
}

function PreviewTable({ fields, rows }: Readonly<{
  fields: DatasetPreview["fields"];
  rows: ReturnType<typeof filterRows>;
}>) {
  if (fields.length === 0) return <p role="status">No table fields are available in this preview.</p>;
  if (rows.length === 0) return <p role="status">No rows match the filter.</p>;

  return (
    <div className="dataset-table-scroll" tabIndex={0} role="region" aria-label="Scrollable dataset preview">
      <table aria-label="Dataset preview rows">
        <thead>
          <tr>{fields.map(({ name, label }) => <th key={name} scope="col">{label}</th>)}</tr>
        </thead>
        <tbody>
          {rows.map(({ index, cells }) => (
            <tr key={index}>
              {fields.map(({ name }) => {
                const value = readCell(cells, name);
                return <td key={name}>{value === null ? "—" : String(value)}</td>;
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
