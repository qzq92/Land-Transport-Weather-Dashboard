import { useState } from "react";
import type { DatasetSummary, DatasetView } from "../api/schema";
import { PageHeader } from "../components/PageElements";
import { DatasetMapCanvas } from "../features/datasets/DatasetMapCanvas";
import { DatasetSearch } from "../features/datasets/DatasetSearch";
import { DatasetWorkspace } from "../features/datasets/DatasetWorkspace";

/** Search and visualisation workspace for data.gov.sg dataset exploration. */
export default function DataGovVisualisePage() {
  const [selection, setSelection] = useState<{
    dataset: DatasetSummary | null;
    view: DatasetView | null;
  }>({ dataset: null, view: null });

  return (
    <div className="page-stack">
      <PageHeader
        title="Ask and Visualise Data.Gov datasets"
        description="Find Singapore’s open datasets and explore a bounded preview in a map, chart or table."
      />
      <div className="dataset-explorer-grid">
        <DatasetSearch
          selectedId={selection.dataset?.dataset_id ?? null}
          onSelect={(dataset, view) => setSelection({ dataset, view })}
        >
          {!selection.dataset && (
            <DatasetMapCanvas label="Singapore base map for data.gov.sg dataset exploration" />
          )}
        </DatasetSearch>
        <DatasetWorkspace selection={selection.dataset} suggestion={selection.view} />
      </div>
    </div>
  );
}
