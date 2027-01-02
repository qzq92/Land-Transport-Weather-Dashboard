import { afterEach, describe, expect, it, vi } from "vitest";
import { ApiError, api, apiGet } from "../api/client";

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("typed API client", () => {
  it("normalizes a raw successful response into an envelope", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ journeys: [] }), {
        status: 200,
        headers: { "Content-Type": "application/json" },
      }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const result = await api.travelTimes();

    expect(result.data).toEqual({ journeys: [] });
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/land-transport/road/travel-times",
      expect.objectContaining({
        headers: { Accept: "application/json" },
      }),
    );
  });

  it("serializes defined query parameters", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ arrivals: [] }), { status: 200 }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await api.buses({ stop_code: "83139", service_no: undefined });

    expect(fetchMock.mock.calls[0][0]).toBe(
      "/api/v1/land-transport/transit/buses?stop_code=83139",
    );
  });

  it("requests traffic speed bands for the supplied viewport", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ segments: [] }), { status: 200 }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await api.trafficSpeedBands({
      south: 1.3,
      west: 103.8,
      north: 1.34,
      east: 103.85,
      zoom: 15,
    });

    expect(fetchMock.mock.calls[0][0]).toBe(
      "/api/v1/land-transport/road/speed-bands?south=1.3&west=103.8&north=1.34&east=103.85&zoom=15",
    );
  });

  it("preserves intentional request cancellation instead of reporting a timeout", async () => {
    const controller = new AbortController();
    const fetchMock = vi.fn(
      (_url: RequestInfo | URL, options?: RequestInit) =>
        new Promise<Response>((_resolve, reject) => {
          options?.signal?.addEventListener(
            "abort",
            () => reject(new DOMException("Aborted", "AbortError")),
            { once: true },
          );
        }),
    );
    vi.stubGlobal("fetch", fetchMock);

    const request = api.trafficSpeedBands(
      {
        south: 1.3,
        west: 103.8,
        north: 1.34,
        east: 103.85,
        zoom: 15,
      },
      controller.signal,
    );
    controller.abort();

    await expect(request).rejects.toMatchObject({ name: "AbortError" });
  });

  it("uses the Land Transport rail status endpoint for the global banner", async () => {
    const fetchMock = vi.fn().mockResolvedValue(
      new Response(JSON.stringify({ state: "normal" }), { status: 200 }),
    );
    vi.stubGlobal("fetch", fetchMock);

    await expect(api.railStatus()).resolves.toMatchObject({ data: { state: "normal" } });
    expect(fetchMock.mock.calls[0][0]).toBe("/api/v1/land-transport/transit/rail/banner");
  });

  it("posts a JSON dataset search and normalizes the raw search response", async () => {
    const body = { status: "ok", results: [], next_page: null, view: null, message: null };
    const fetchMock = vi.fn().mockResolvedValue(new Response(JSON.stringify(body)));
    vi.stubGlobal("fetch", fetchMock);
    const search = { query: "parks", mode: "keyword", page: 2 } as const;

    await expect(api.searchDatasets(search)).resolves.toEqual({ data: body });
    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/datasets/search",
      expect.objectContaining({
        method: "POST",
        headers: { Accept: "application/json", "Content-Type": "application/json" },
        body: JSON.stringify(search),
      }),
    );
  });

  it("throws a structured error for non-success responses", async () => {
    vi.stubGlobal(
      "fetch",
      vi.fn().mockResolvedValue(
        new Response(JSON.stringify({ detail: "Service unavailable" }), {
          status: 503,
        }),
      ),
    );

    await expect(apiGet("/api/v1/dashboard")).rejects.toEqual(
      expect.objectContaining<ApiError>({
        name: "ApiError",
        message: "Service unavailable",
        status: 503,
      }),
    );
  });
});
