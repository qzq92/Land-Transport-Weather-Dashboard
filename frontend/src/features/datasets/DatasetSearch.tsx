import { type FormEvent, type ReactNode, useId, useState } from "react";
import { useDatasetAssistantStatus, useDatasetSearch } from "../../api/queries";
import type {
  DatasetSearchRequest,
  DatasetSearchResponse,
  DatasetSummary,
  DatasetView,
} from "../../api/schema";
import { DataPanel } from "../../components/DataPanel";
import { DatasetMetadata } from "./DatasetMetadata";

type SearchSubmission = Omit<DatasetSearchRequest, "page">;

const MIN_QUERY_LENGTH = 2;
const MAX_QUERY_LENGTH = 200;
const SEARCH_STATUS = {
  out_of_scope: "I am unable to proceed with your request",
  unsupported_source: "That source is not supported. Use a Data.gov.sg dataset link or ID.",
  assistant_unavailable: "Dataset search is temporarily unavailable. Please try again.",
} satisfies Record<Exclude<DatasetSearchResponse["status"], "ok">, string>;
const ASSISTANT_STATUS_LABEL = {
  enabled: "Assistant enabled",
  disabled: "Assistant disabled",
  checking: "Checking assistant status…",
  unknown: "Assistant status unknown",
} as const;

function getAssistantStatus(
  enabled: boolean | undefined,
  isFetching: boolean,
): keyof typeof ASSISTANT_STATUS_LABEL {
  if (enabled === true) return "enabled";
  if (enabled === false) return "disabled";
  return isFetching ? "checking" : "unknown";
}

/** Performs explicit metadata search and reports a dataset only when the user selects it. */
export function DatasetSearch({
  selectedId,
  onSelect,
  children,
}: Readonly<{
  selectedId: string | null;
  onSelect: (dataset: DatasetSummary | null, view: DatasetView | null) => void;
  children?: ReactNode;
}>) {
  const instance = useId();
  const [query, setQuery] = useState("");
  const [submission, setSubmission] = useState<SearchSubmission | null>(null);
  const [revision, setRevision] = useState(0);
  const [notice, setNotice] = useState("");
  const assistant = useDatasetAssistantStatus();
  const assistantStatus = getAssistantStatus(
    assistant.isError ? undefined : assistant.data?.data?.enabled,
    assistant.isFetching,
  );
  const assistantDisabled = assistantStatus === "disabled";
  const { search, cancel } = useDatasetSearch(`${instance}:${revision}`, submission);
  const pages = search.data?.pages ?? [];
  const lastPage = pages.at(-1);
  const results = new Map<string, { dataset: DatasetSummary; view: DatasetView | null }>();
  for (const page of pages) {
    if (page.status !== "ok") continue;
    for (const dataset of page.results) {
      if (!results.has(dataset.dataset_id)) {
        results.set(dataset.dataset_id, { dataset, view: page.view });
      }
    }
  }

  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const text = query.trim();
    if (text.length < MIN_QUERY_LENGTH) {
      setNotice(`Enter at least ${MIN_QUERY_LENGTH} characters.`);
      return;
    }
    void cancel();
    setNotice("");
    setRevision((value) => value + 1);
    setSubmission({ query: text, mode: assistantDisabled ? "keyword" : "assisted" });
    onSelect(null, null);
  }

  function cancelSearch() {
    void cancel();
    if (pages.length === 0) setSubmission(null);
    setNotice("Search cancelled.");
  }

  function loadMore() {
    setNotice("");
    void search.fetchNextPage();
  }

  let statusMessage = notice;
  if (search.isFetching) {
    statusMessage = search.isFetchingNextPage ? "Loading more datasets…" : "Searching datasets…";
  } else if (!notice && lastPage?.status === "ok") {
    statusMessage = results.size > 0
      ? `${results.size} ${results.size === 1 ? "dataset" : "datasets"} loaded.`
      : "No datasets found on the pages searched.";
  }
  const searchMessage = lastPage?.status === "ok" ? lastPage.message : null;

  return (
    <DataPanel
      title="Search datasets"
      eyebrow="Data.gov.sg catalog"
      className="dataset-search-panel"
      action={
        <span className="dataset-assistant-badge" data-state={assistantStatus} aria-live="polite">
          {ASSISTANT_STATUS_LABEL[assistantStatus]}
        </span>
      }
    >
      <form className="dataset-search-form" onSubmit={submit}>
        <label htmlFor={`${instance}-query`}>Search Data.gov.sg datasets</label>
        <div className="dataset-search-controls">
          <input
            id={`${instance}-query`}
            type="search"
            value={query}
            maxLength={MAX_QUERY_LENGTH}
            placeholder="e.g. Show school enrolment over time"
            aria-describedby={`${instance}-search-help ${instance}-assisted`}
            onChange={(event) => {
              setQuery(event.target.value);
              setNotice("");
            }}
          />
          <button type="submit" aria-describedby={`${instance}-assisted`}>
            {assistantDisabled ? "Search datasets" : "Search with assistant"}
          </button>
        </div>
        <p id={`${instance}-search-help`} className="dataset-note">
          Ask for a public dataset, search by topic, or paste a Data.gov.sg dataset link or ID.
        </p>
        <p id={`${instance}-assisted`} className="dataset-note">
          {assistantDisabled
            ? "Search uses the Data.gov.sg catalog without sending your query to a hosted AI provider."
            : (
                <>
                  Your query may be sent to a hosted AI provider when searching or loading more results.
                  If the assistant is unavailable, the catalog is searched by keyword.
                </>
              )}
        </p>
      </form>

      <div className="dataset-status" role="status">
        {statusMessage}
        {searchMessage && <p className="dataset-note">{searchMessage}</p>}
      </div>
      {search.isFetching && (
        <button type="button" onClick={cancelSearch}>Cancel search</button>
      )}
      {search.isError && (
        <p className="dataset-search-notice" role="alert">
          {search.isFetchNextPageError
            ? "Could not load more datasets. The results already loaded are still available."
            : "Could not search datasets. Please try again."}
        </p>
      )}
      {lastPage && lastPage.status !== "ok" && (
        <p className="dataset-search-notice" role="alert">
          {lastPage.message ?? SEARCH_STATUS[lastPage.status]}
        </p>
      )}
      {results.size > 0 && (
        <ul className="dataset-results" aria-label="Dataset search results">
          {[...results.values()].map(({ dataset, view }) => (
            <li key={dataset.dataset_id}>
              <button
                type="button"
                aria-pressed={selectedId === dataset.dataset_id}
                onClick={() => onSelect(dataset, view)}
              >
                {dataset.title}
              </button>
              <DatasetMetadata dataset={dataset} />
            </li>
          ))}
        </ul>
      )}
      {search.hasNextPage && (
        <button type="button" disabled={search.isFetching} onClick={loadMore}>
          Load more datasets
        </button>
      )}
      {children}
    </DataPanel>
  );
}
