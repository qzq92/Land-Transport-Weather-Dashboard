import { type FormEvent, useState } from "react";
import { DataPanel } from "../components/DataPanel";
import { MapView } from "../components/MapView";
import { PageHeader } from "../components/PageElements";

/** Search and visualisation workspace for data.gov.sg dataset exploration. */
export default function DataGovVisualisePage() {
  const [query, setQuery] = useState("");
  const [searchNotice, setSearchNotice] = useState("");

  function submitSearch(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (query.trim()) {
      setSearchNotice(
        "Dataset search will be available when catalog retrieval is connected.",
      );
    }
  }

  return (
    <div className="page-stack">
      <PageHeader
        title="Ask and Visualise Data.Gov datasets"
        description="Explore Singapore’s open datasets with a map and a dedicated visualisation workspace."
      />
      <div className="dataset-explorer-grid">
        <DataPanel
          title="Search datasets"
          eyebrow="Singapore base map"
          className="dataset-search-panel"
        >
          <form className="dataset-search-form" onSubmit={submitSearch}>
            <label htmlFor="data-gov-dataset-query">
              Search Data.gov.sg datasets
            </label>
            <div className="dataset-search-controls">
              <input
                id="data-gov-dataset-query"
                type="search"
                value={query}
                maxLength={200}
                placeholder="Search by dataset or topic"
                onChange={(event) => {
                  setQuery(event.target.value);
                  setSearchNotice("");
                }}
              />
              <button type="submit">Search</button>
            </div>
            {searchNotice && (
              <p className="dataset-search-notice" role="status">
                {searchNotice}
              </p>
            )}
          </form>
          <div className="dataset-search-map">
            <MapView
              points={[]}
              height={480}
              ariaLabel="Singapore base map for data.gov.sg dataset exploration"
            />
          </div>
        </DataPanel>

        <DataPanel
          title="Visualisation dashboard"
          eyebrow="Selected dataset"
          className="dataset-visualisation-panel"
        >
          <div className="dataset-visualisation-canvas" />
        </DataPanel>
      </div>
    </div>
  );
}
