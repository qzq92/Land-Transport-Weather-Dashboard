import { useMemo, useState } from "react";
import type { DatasetGeometry } from "../../api/schema";
import { DatasetMapCanvas } from "./DatasetMapCanvas";
import { FieldSelect } from "./FieldSelect";
import { coordinateFeatures, type CoordinateFields, defaultCoordinate, hasCoordinatePair, nativeFeatures } from "./previewGeometry";
import type { IndexedRow } from "./previewModel";

/** Lets the user map native geometries or explicitly choose WGS84 coordinate columns. */
export function DatasetMap({ coordinates, geometries, hasGeometry, rows }: Readonly<{
  coordinates: CoordinateFields;
  geometries: DatasetGeometry[];
  hasGeometry: boolean;
  rows: IndexedRow[];
}>) {
  const [useGeometry, setUseGeometry] = useState(hasGeometry);
  const [latitude, setLatitude] = useState(() => defaultCoordinate(coordinates.latitude, "latitude"));
  const [longitude, setLongitude] = useState(() => defaultCoordinate(coordinates.longitude, "longitude"));
  const canChooseCoordinates = hasCoordinatePair(coordinates);
  const showGeometry = hasGeometry && (useGeometry || !canChooseCoordinates);
  const features = useMemo(() => showGeometry
    ? nativeFeatures(geometries, rows)
    : coordinateFeatures(rows, latitude, longitude),
  [geometries, latitude, longitude, rows, showGeometry]);

  if (!hasGeometry && !canChooseCoordinates) {
    return <p role="status">No supported geometry or WGS84 coordinate columns are available in this preview.</p>;
  }

  return (
    <div className="dataset-view">
      {hasGeometry && canChooseCoordinates && (
        <label className="dataset-field">
          Map data
          <select value={showGeometry ? "geometry" : "columns"}
            onChange={(event) => setUseGeometry(event.target.value === "geometry")}>
            <option value="geometry">Dataset geometry</option>
            <option value="columns">Latitude and longitude columns</option>
          </select>
        </label>
      )}
      {!showGeometry && (
        <>
          <div className="dataset-view-controls">
            <FieldSelect label="Latitude column" fields={coordinates.latitude.filter(({ name }) => name !== longitude)}
              value={latitude} onChange={setLatitude} />
            <FieldSelect label="Longitude column" fields={coordinates.longitude.filter(({ name }) => name !== latitude)}
              value={longitude} onChange={setLongitude} />
          </div>
          <p className="dataset-note">Choose WGS84 coordinates in decimal degrees. Rows with invalid values are skipped.</p>
        </>
      )}
      <p className="dataset-note" role="status">
        {features.features.length > 0
          ? `${features.features.length} ${features.features.length === 1 ? "feature" : "features"} mapped from the preview.`
          : "No valid locations to map for the current selection and filter."}
      </p>
      <DatasetMapCanvas label="Selected dataset on OneMap" features={features} />
    </div>
  );
}
