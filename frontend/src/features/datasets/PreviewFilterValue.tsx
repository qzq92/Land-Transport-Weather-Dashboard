import type { DatasetField } from "../../api/schema";

/** Provides a value control appropriate for the selected preview field. */
export function PreviewFilterValue({
  field,
  value,
  onChange,
}: Readonly<{
  field?: DatasetField;
  value: string;
  onChange: (value: string) => void;
}>) {
  if (field?.kind === "boolean") {
    return (
      <label className="dataset-field">
        Filter by boolean
        <select value={value} onChange={(event) => onChange(event.target.value)}>
          <option value="">Any value</option>
          <option value="true">True</option>
          <option value="false">False</option>
        </select>
      </label>
    );
  }
  const control = field?.kind === "number"
    ? { type: "number", label: "Filter by exact number" }
    : field?.kind === "date"
      ? { type: "date", label: "Filter by date" }
      : { type: "search", label: "Filter rows by text" };
  return (
    <label className="dataset-field">
      {control.label}
      <input
        type={control.type}
        step={control.type === "number" ? "any" : undefined}
        value={value}
        onChange={(event) => onChange(event.target.value)}
      />
    </label>
  );
}
