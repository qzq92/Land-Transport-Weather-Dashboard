import { Link } from "react-router-dom";
import type { DatasetSummary } from "../../api/schema";

function externalDatasetUrl(value: string | null) {
  if (!value) return null;
  try {
    const url = new URL(value);
    return ["https:", "http:"].includes(url.protocol) && !url.username && !url.password
      ? url.href
      : null;
  } catch {
    return null;
  }
}

function internalDatasetRoute(value: string | null) {
  if (!value?.startsWith("/") || value.startsWith("//") || value.includes("\\")) return null;
  try {
    const url = new URL(value, window.location.origin);
    return url.origin === window.location.origin && !url.pathname.startsWith("//")
      ? `${url.pathname}${url.search}${url.hash}`
      : null;
  } catch {
    return null;
  }
}

/** Displays external attribution and local dashboard links without fetching dataset contents. */
export function DatasetMetadata({ dataset }: Readonly<{ dataset: DatasetSummary }>) {
  const updated = dataset.updated_at?.slice(0, 10);
  const source = externalDatasetUrl(dataset.source_url);
  const route = internalDatasetRoute(dataset.live_url);
  const live = route ? null : externalDatasetUrl(dataset.live_url);

  return (
    <>
      <p className="dataset-note">
        {dataset.agency || "Agency not listed"} · {dataset.format || "Format not listed"} ·{" "}
        {updated ? `Updated ${updated}` : "Update date not listed"}
      </p>
      {(source || route || live) && (
        <div className="dataset-links">
          {source && <a href={source}>Data.gov.sg source</a>}
          {route && <Link to={route}>Open live view</Link>}
          {live && <a href={live}>Open live view</a>}
        </div>
      )}
    </>
  );
}
