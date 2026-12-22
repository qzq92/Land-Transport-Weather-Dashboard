import type { DatasetField } from "../../api/schema";

/** Provides one labelled selector for compatible preview fields. */
export function FieldSelect({ label, fields, value, onChange, emptyLabel = "Select a field" }: Readonly<{
  label: string;
  fields: DatasetField[];
  value: string;
  onChange: (value: string) => void;
  emptyLabel?: string;
}>) {
  return (
    <label className="dataset-field">
      {label}
      <select value={value} onChange={(event) => onChange(event.target.value)} disabled={fields.length === 0}>
        <option value="">{emptyLabel}</option>
        {fields.map(({ name, label: fieldLabel }) => (
          <option key={name} value={name}>{fieldLabel}</option>
        ))}
      </select>
    </label>
  );
}
