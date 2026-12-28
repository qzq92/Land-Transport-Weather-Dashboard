import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { act, render, screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter } from "react-router-dom";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { DatasetAssistantStatus, DatasetPreview, DatasetSearchResponse, DatasetSummary } from "../api/schema";
import DataGovVisualisePage from "../pages/DataGovVisualisePage";

vi.mock("../features/datasets/DatasetMapCanvas", () => ({
  DatasetMapCanvas: ({ label }: { label: string }) => <div role="region" aria-label={label} />,
}));

vi.mock("plotly.js-basic-dist-min", () => ({ default: {} }));
vi.mock("react-plotly.js/factory", () => ({ default: () => () => null }));

const parks: DatasetSummary = {
  dataset_id: "d_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
  title: "Public parks",
  agency: "National Parks Board",
  format: "CSV",
  updated_at: "2026-01-03T00:00:00Z",
  source_url: "https://data.gov.sg/datasets/d_aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/view",
  live_url: "/environment",
};
const trails: DatasetSummary = { ...parks, dataset_id: "d_bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb", title: "Park trails" };
const preview: DatasetPreview = {
  dataset: parks,
  fields: [
    { name: "district", label: "District", kind: "string" },
    { name: "year", label: "Year", kind: "number" },
    { name: "visits", label: "Visits", kind: "number" },
    { name: "lat", label: "Latitude", kind: "number" },
    { name: "lon", label: "Longitude", kind: "number" },
  ],
  rows: [
    { district: "Bedok", year: 2025, visits: 10, lat: 1.32, lon: 103.92 },
    { district: "Bedok", year: 2025, visits: 20, lat: 1.33, lon: 103.93 },
    { district: "Clementi", year: 2026, visits: 900, lat: 91, lon: 103.78 },
  ],
  geometries: [],
  total_rows: 50,
  truncated: true,
  message: null,
};

function response(data: DatasetAssistantStatus | DatasetSearchResponse | DatasetPreview, status = 200) {
  return new Response(JSON.stringify(data), { status });
}

function page(results = [parks], options: Partial<DatasetSearchResponse> = {}): DatasetSearchResponse {
  return { status: "ok", results, next_page: null, view: null, message: null, ...options };
}

function pendingResponse() {
  let resolve!: (value: Response) => void;
  const promise = new Promise<Response>((done) => { resolve = done; });
  return { promise, resolve };
}

function renderWorkspace(assistantStatus = Promise.resolve(response({ enabled: true }))) {
  const fetchMock = vi.fn<(input: string, init?: RequestInit) => Promise<Response>>();
  const statusMock = vi.fn(() => assistantStatus);
  vi.stubGlobal("fetch", (input: string, init?: RequestInit) =>
    input === "/api/v1/datasets/assistant/status" && (init?.method ?? "GET") === "GET"
      ? statusMock()
      : fetchMock(input, init),
  );
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter><DataGovVisualisePage /></MemoryRouter>
    </QueryClientProvider>,
  );
  return { fetchMock, statusMock, user: userEvent.setup() };
}

function searchbox() {
  return screen.getByRole("searchbox", { name: "Search Data.gov.sg datasets" });
}

afterEach(() => vi.unstubAllGlobals());

describe("data.gov.sg visualisation workspace", () => {
  it("shows the OneMap base map and checks assistant status without starting a search", async () => {
    const status = pendingResponse();
    const { fetchMock, statusMock, user } = renderWorkspace(status.promise);
    expect(screen.getByRole("heading", { name: "Ask and Visualise Data.Gov datasets" })).toBeVisible();
    expect(screen.getByRole("heading", { name: "Visualisation dashboard" })).toBeVisible();
    expect(screen.getByRole("region", { name: "Singapore base map for data.gov.sg dataset exploration" })).toBeVisible();
    expect(screen.getByText("Checking assistant status…")).toHaveAttribute("aria-live", "polite");
    await act(async () => status.resolve(response({ enabled: true })));
    expect(await screen.findByText("Assistant enabled")).toBeVisible();
    expect(statusMock).toHaveBeenCalledTimes(1);
    expect(screen.getByRole("button", { name: "Search with assistant" })).toHaveAccessibleDescription(
      /your query may be sent to a hosted AI provider/i,
    );
    expect(screen.queryByRole("button", { name: "Search keywords" })).not.toBeInTheDocument();
    await user.type(searchbox(), "parks");
    expect(fetchMock).not.toHaveBeenCalled();
  });

  it("uses explicit keyword search and keeps previews opt-in when the assistant is disabled", async () => {
    const { fetchMock, user } = renderWorkspace(Promise.resolve(response({ enabled: false })));
    fetchMock.mockResolvedValueOnce(response(page([parks], { next_page: 2 })))
      .mockResolvedValueOnce(response(page([trails])));
    expect(await screen.findByText("Assistant disabled")).toBeVisible();
    const submit = screen.getByRole("button", { name: "Search datasets" });
    expect(submit).toHaveAccessibleDescription(/without sending your query to a hosted AI provider/);
    await user.type(searchbox(), "parks");
    await user.click(submit);
    expect(await screen.findByRole("button", { name: parks.title })).toBeVisible();
    expect(JSON.parse(String(fetchMock.mock.calls[0][1]?.body))).toEqual({
      query: "parks", mode: "keyword", page: 1,
    });

    await user.click(screen.getByRole("button", { name: "Load more datasets" }));
    expect(await screen.findByRole("button", { name: trails.title })).toBeVisible();
    expect(JSON.parse(String(fetchMock.mock.calls[1][1]?.body))).toMatchObject({
      mode: "keyword", page: 2,
    });
    expect(fetchMock).toHaveBeenCalledTimes(2);
    expect(screen.queryByRole("table", { name: "Dataset preview rows" })).not.toBeInTheDocument();
  });

  it("reports an unknown status and allows search when the status endpoint fails", async () => {
    const { fetchMock, user } = renderWorkspace(Promise.resolve(response({ enabled: false }, 503)));
    fetchMock.mockResolvedValueOnce(response(page()));
    expect(await screen.findByText("Assistant status unknown")).toBeVisible();
    await user.type(searchbox(), "parks{Enter}");
    expect(await screen.findByRole("button", { name: parks.title })).toBeVisible();
    expect(JSON.parse(String(fetchMock.mock.calls[0][1]?.body))).toMatchObject({ mode: "assisted" });
  });

  it("appends and deduplicates results without previewing a dataset until selected", async () => {
    const { fetchMock, user } = renderWorkspace();
    fetchMock.mockResolvedValueOnce(response(page([parks], { next_page: 2 })))
      .mockResolvedValueOnce(response(page([parks, trails])))
      .mockResolvedValueOnce(response(preview));

    await user.type(searchbox(), `${parks.source_url}{Enter}`);
    expect(await screen.findByRole("button", { name: parks.title })).toBeVisible();
    expect(screen.getByText(/National Parks Board · CSV · Updated 2026-01-03/)).toBeVisible();
    expect(screen.getByRole("link", { name: "Data.gov.sg source" })).toHaveAttribute("href", parks.source_url);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(JSON.parse(String(fetchMock.mock.calls[0][1]?.body))).toEqual({
      query: parks.source_url, mode: "assisted", page: 1,
    });

    await user.click(screen.getByRole("button", { name: "Load more datasets" }));
    expect(await screen.findByRole("button", { name: trails.title })).toBeVisible();
    expect(screen.getAllByRole("button", { name: parks.title })).toHaveLength(1);
    expect(JSON.parse(String(fetchMock.mock.calls[1][1]?.body))).toMatchObject({
      mode: "assisted", page: 2,
    });
    expect(fetchMock).toHaveBeenCalledTimes(2);

    await user.click(screen.getByRole("button", { name: parks.title }));
    expect(await screen.findByRole("table", { name: "Dataset preview rows" })).toBeVisible();
    expect(fetchMock.mock.calls[2][0]).toBe(`/api/v1/datasets/${parks.dataset_id}/preview`);
    expect(screen.getByText(/3 of 50 dataset rows. This preview is incomplete./)).toBeVisible();
    const workspace = screen.getByRole("heading", { name: "Visualisation dashboard" }).closest("section")!;
    expect(within(workspace).getByRole("link", { name: "Open live view" })).toHaveAttribute("href", parks.live_url);
  });

  it("shares the row filter across table, WGS84 map, and compatible chart configurations", async () => {
    const { fetchMock, user } = renderWorkspace();
    fetchMock.mockResolvedValueOnce(response(page([parks], { view: "line" })))
      .mockResolvedValueOnce(response(preview));
    await user.type(searchbox(), "Trend in park visits");
    await user.click(screen.getByRole("button", { name: "Search with assistant" }));
    expect(JSON.parse(String(fetchMock.mock.calls[0][1]?.body))).toMatchObject({ mode: "assisted" });

    await user.click(await screen.findByRole("button", { name: parks.title }));
    expect(await screen.findByRole("button", { name: "Line chart", pressed: true })).toBeVisible();
    const xAxis = screen.getByRole("combobox", { name: "X-axis field" });
    expect(within(xAxis).queryByRole("option", { name: "District" })).not.toBeInTheDocument();
    await user.selectOptions(screen.getByRole("combobox", { name: "Filter field" }), "district");
    await user.type(screen.getByRole("searchbox", { name: "Filter rows by text" }), "bedok");
    await user.selectOptions(xAxis, "year");
    await user.selectOptions(screen.getByRole("combobox", { name: "Aggregation" }), "average");
    await user.selectOptions(screen.getByRole("combobox", { name: "Numeric measure" }), "visits");
    expect(await screen.findByRole("figure", { name: /Average of Visits by Year/ })).toBeVisible();
    await user.click(screen.getByText("Show chart values"));
    expect(screen.getByRole("cell", { name: "15" })).toBeVisible();
    expect(screen.queryByRole("cell", { name: "900" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Bar chart" }));
    expect(within(screen.getByRole("combobox", { name: "X-axis field" })).getByRole("option", { name: "District" })).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Map" }));
    expect(screen.getByRole("region", { name: "Selected dataset on OneMap" })).toBeVisible();
    expect(screen.getByText("2 features mapped from the preview.")).toBeVisible();
    await user.clear(screen.getByRole("searchbox", { name: "Filter rows by text" }));
    await user.type(screen.getByRole("searchbox", { name: "Filter rows by text" }), "clementi");
    expect(screen.getByText(/No valid locations to map/)).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Table" }));
    expect(screen.queryByRole("cell", { name: "Bedok" })).not.toBeInTheDocument();
    expect(screen.getByRole("cell", { name: "Clementi" })).toBeVisible();
  });

  it("cancels a superseded search and ignores its late response", async () => {
    const { fetchMock, user } = renderWorkspace();
    const stale = pendingResponse();
    fetchMock.mockReturnValueOnce(stale.promise).mockResolvedValueOnce(response(page([trails])));
    await user.type(searchbox(), "old search{Enter}");
    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));
    const signal = fetchMock.mock.calls[0][1]?.signal;
    await user.clear(searchbox());
    await user.type(searchbox(), "new search{Enter}");
    expect(await screen.findByRole("button", { name: trails.title })).toBeVisible();
    expect(signal?.aborted).toBe(true);

    await act(async () => stale.resolve(response(page())));
    expect(screen.queryByRole("button", { name: parks.title })).not.toBeInTheDocument();
  });

  it("can cancel a continuation without discarding the earlier results", async () => {
    const { fetchMock, user } = renderWorkspace();
    const continuation = pendingResponse();
    fetchMock.mockResolvedValueOnce(response(page([parks], { next_page: 2 })))
      .mockReturnValueOnce(continuation.promise)
      .mockResolvedValueOnce(response(page([trails])));
    await user.type(searchbox(), "park{Enter}");
    await user.click(await screen.findByRole("button", { name: "Load more datasets" }));
    const signal = fetchMock.mock.calls[1][1]?.signal;
    await user.click(screen.getByRole("button", { name: "Cancel search" }));
    expect(signal?.aborted).toBe(true);
    expect(screen.getByText("Search cancelled.")).toBeVisible();
    expect(screen.getByRole("button", { name: parks.title })).toBeVisible();
    expect(screen.getByRole("button", { name: "Load more datasets" })).toBeEnabled();
    await act(async () => continuation.resolve(response(page([trails]))));
    expect(screen.queryByRole("button", { name: trails.title })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Load more datasets" }));
    expect(await screen.findByRole("button", { name: trails.title })).toBeVisible();
    expect(screen.queryByText("Search cancelled.")).not.toBeInTheDocument();
  });

  it.each([
    ["out_of_scope", /^I am unable to proceed with your request$/],
    ["unsupported_source", /source is not supported/],
    ["assistant_unavailable", /Dataset search is temporarily unavailable/],
  ] as const)("shows the %s status without submitting another request", async (status, message) => {
    const { fetchMock, user } = renderWorkspace();
    fetchMock.mockResolvedValueOnce(response(page([], { status })));
    await user.type(searchbox(), "Ask a question");
    await user.click(screen.getByRole("button", { name: "Search with assistant" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(message);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("list", { name: "Dataset search results" })).not.toBeInTheDocument();
  });

  it("announces automatic keyword fallback and previews only the selected result", async () => {
    const { fetchMock, user } = renderWorkspace();
    const fallbackNotice = "Assistant unavailable for this batch. Showing Data.gov.sg keyword results.";
    fetchMock.mockResolvedValueOnce(response(page([parks], { message: fallbackNotice })))
      .mockResolvedValueOnce(response(preview));

    await user.type(searchbox(), "Show me public parks{Enter}");
    const result = await screen.findByRole("button", { name: parks.title });
    expect(screen.getByRole("status")).toHaveTextContent(fallbackNotice);
    expect(fetchMock).toHaveBeenCalledTimes(1);
    expect(screen.queryByRole("table", { name: "Dataset preview rows" })).not.toBeInTheDocument();

    await user.click(result);
    expect(await screen.findByRole("table", { name: "Dataset preview rows" })).toBeVisible();
    expect(fetchMock.mock.calls[1][0]).toBe(`/api/v1/datasets/${parks.dataset_id}/preview`);
  });

  it("shows preview transport failures, can retry, and keeps links for an unsupported format", async () => {
    const { fetchMock, user } = renderWorkspace();
    fetchMock.mockResolvedValueOnce(response(page()))
      .mockResolvedValueOnce(response(preview, 503))
      .mockResolvedValueOnce(response({
        ...preview, fields: [], rows: [], total_rows: null, truncated: false, message: "This format is not supported.",
      }));
    await user.type(searchbox(), "parks{Enter}");
    await user.click(await screen.findByRole("button", { name: parks.title }));
    expect(await screen.findByRole("alert")).toHaveTextContent("Could not load this dataset preview.");
    await user.click(screen.getByRole("button", { name: "Retry preview" }));
    expect(await screen.findByText("This format is not supported.")).toBeVisible();
    expect(screen.getByText(/dataset total is unknown/)).toBeVisible();
    expect(screen.queryByRole("button", { name: "Table" })).not.toBeInTheDocument();
  });

  it("does not display a late preview after the user selects another dataset", async () => {
    const { fetchMock, user } = renderWorkspace();
    const stale = pendingResponse();
    fetchMock.mockResolvedValueOnce(response(page([parks, trails]))).mockReturnValueOnce(stale.promise)
      .mockResolvedValueOnce(response({ ...preview, dataset: trails, rows: [] }));
    await user.type(searchbox(), "park{Enter}");
    await user.click(await screen.findByRole("button", { name: parks.title }));
    const signal = fetchMock.mock.calls[1][1]?.signal;
    await user.click(screen.getByRole("button", { name: trails.title }));
    expect(await screen.findByRole("heading", { name: trails.title })).toBeVisible();
    await act(async () => stale.resolve(response(preview)));
    expect(signal?.aborted).toBe(true);
    expect(screen.queryByRole("heading", { name: parks.title })).not.toBeInTheDocument();
  });
});
