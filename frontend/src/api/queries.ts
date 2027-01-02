import { useInfiniteQuery, useQuery, useQueryClient } from "@tanstack/react-query";
import { api } from "./client";
import type {
  ApiEnvelope,
  BusRouteData,
  BusStopLocations,
  BusesData,
  DatasetSearchRequest,
  HealthcareData,
  NearbyData,
  SearchPlace,
} from "./schema";

const LIVE_QUERY_OPTIONS = {
  staleTime: 60_000,
  refetchInterval: 120_000,
  retry: 2,
} as const;

/** Loads the aggregated dashboard data. */
export const useDashboard = () =>
  useQuery({
    queryKey: ["dashboard"],
    queryFn: ({ signal }) => api.dashboard(signal),
    ...LIVE_QUERY_OPTIONS,
  });

/** Loads realtime weather observations and alerts. */
export const useWeather = () =>
  useQuery({
    queryKey: ["weather", "realtime"],
    queryFn: ({ signal }) => api.weather(signal),
    ...LIVE_QUERY_OPTIONS,
  });

/**
 * Loads all supported weather forecast horizons with per-period status.
 * @returns The query state for the combined forecast response.
 * @example
 * ```ts
 * const { data } = useWeatherForecasts();
 * ```
 */
export const useWeatherForecasts = () =>
  useQuery({
    queryKey: ["weather", "forecasts"],
    queryFn: ({ signal }) => api.weatherForecasts(signal),
    staleTime: 5 * 60_000,
    refetchInterval: 10 * 60_000,
    retry: 2,
  });

/** Loads the latest 70 km weather-radar image only when its view is selected. */
export const useWeatherRadar = (enabled: boolean) =>
  useQuery({
    queryKey: ["weather", "radar", "70km"],
    queryFn: ({ signal }) => api.weatherRadar(signal),
    enabled,
    staleTime: 4 * 60_000,
    refetchInterval: 4 * 60_000,
    retry: 2,
  });

/** Loads PSI, UV, WBGT, and disease-cluster data. */
export const useEnvironment = () =>
  useQuery({
    queryKey: ["environment"],
    queryFn: ({ signal }) => api.environment(signal),
    staleTime: 5 * 60_000,
    retry: 2,
  });

/** Loads road transport metrics and map layers. */
export const useTransport = () =>
  useQuery({
    queryKey: ["transport"],
    queryFn: ({ signal }) => api.transport(signal),
    ...LIVE_QUERY_OPTIONS,
  });

/**
 * Loads LTA traffic-speed segments for one visible map viewport.
 * @param enabled - Whether the user-selected layer is active at sufficient zoom.
 * @param bounds - Debounced viewport edges and Leaflet zoom level.
 * @returns The query state for visible traffic-speed segments.
 * @example
 * ```ts
 * const query = useTrafficSpeedBands(true, {
 *   south: 1.3, west: 103.8, north: 1.34, east: 103.85, zoom: 15,
 * });
 * ```
 */
export const useTrafficSpeedBands = (
  enabled: boolean,
  bounds?: {
    south: number;
    west: number;
    north: number;
    east: number;
    zoom: number;
  },
) =>
  useQuery({
    queryKey: ["transport", "traffic-speed-bands", bounds],
    queryFn: ({ signal }) => {
      if (!bounds) throw new Error("Traffic speed-band viewport is required");
      return api.trafficSpeedBands(bounds, signal);
    },
    enabled: enabled && Boolean(bounds),
    staleTime: 4 * 60_000,
    refetchInterval: enabled && bounds ? 5 * 60_000 : false,
    retry: 1,
  });

/** Loads expressway travel-time estimates. */
export const useTravelTimes = () =>
  useQuery({
    queryKey: ["transport", "travel-times"],
    queryFn: ({ signal }) => api.travelTimes(signal),
    ...LIVE_QUERY_OPTIONS,
  });

/** Loads traffic camera metadata and image URLs. */
export const useCameras = () =>
  useQuery({
    queryKey: ["transport", "cameras"],
    queryFn: ({ signal }) => api.cameras(signal),
    ...LIVE_QUERY_OPTIONS,
  });

/** Loads the aggregate rail status banner. */
export const useRailStatus = () =>
  useQuery({
    queryKey: ["transit", "rail", "banner"],
    queryFn: ({ signal }) => api.railStatus(signal),
    ...LIVE_QUERY_OPTIONS,
  });

/**
 * Loads realtime crowd observations for one LTA train-line code.
 * @param trainLine - LTA line code such as `CCL` or `NSL`.
 * @param enabled - When false, the query does not run.
 */
export const useCrowding = (trainLine: string, enabled = true) =>
  useQuery({
    queryKey: ["transit", "crowding", trainLine],
    queryFn: ({ signal }) => api.crowding(trainLine, signal),
    enabled,
    ...LIVE_QUERY_OPTIONS,
  });

/**
 * Loads 24-hour crowd forecasts for one LTA train-line code.
 * @param trainLine - LTA line code such as `CCL` or `NSL`.
 * @param enabled - When false, the query does not run.
 */
export const useCrowdForecast = (trainLine: string, enabled = true) =>
  useQuery({
    queryKey: ["transit", "crowding", "forecast", trainLine],
    queryFn: ({ signal }) => api.crowdForecast(trainLine, signal),
    enabled,
    ...LIVE_QUERY_OPTIONS,
  });

/**
 * Loads arrival predictions for a bus stop code.
 * @param stopCode - Five-digit LTA bus stop code.
 */
export function useBuses(stopCode: string) {
  return useQuery<ApiEnvelope<BusesData>>({
    queryKey: ["transit", "buses", stopCode],
    queryFn: ({ signal }) => api.buses({ stop_code: stopCode }, signal),
    enabled: Boolean(stopCode),
    staleTime: 15_000,
    refetchInterval: 30_000,
    retry: 1,
  });
}

/**
 * Loads the optional bus-stop map layer when enabled.
 * @param enabled - When false, the large stop directory is not fetched.
 */
export function useBusLocations(enabled: boolean) {
  return useQuery<ApiEnvelope<BusStopLocations>>({
    queryKey: ["transit", "bus-locations"],
    queryFn: ({ signal }) => api.busLocations(signal),
    enabled,
    staleTime: 24 * 60 * 60_000,
    retry: 1,
  });
}

/**
 * Loads the ordered route directions for a bus service.
 * @param serviceNo - One- to four-character LTA service number.
 */
export function useBusRoute(serviceNo: string) {
  return useQuery<ApiEnvelope<BusRouteData>>({
    queryKey: ["transit", "bus-route", serviceNo],
    queryFn: ({ signal }) => api.busRoute(serviceNo, signal),
    enabled: Boolean(serviceNo),
    staleTime: 60_000,
    refetchInterval: 120_000,
    retry: 1,
  });
}

/** Loads official emergency-department queue estimates. */
export const useHealthcareWaitTimes = () =>
  useQuery<ApiEnvelope<HealthcareData>>({
    queryKey: ["healthcare", "wait-times"],
    queryFn: ({ signal }) => api.healthcareWaitTimes(signal),
    staleTime: 5 * 60_000,
    refetchInterval: 10 * 60_000,
    retry: 1,
  });

/**
 * Loads nearby facilities and live bus-stop arrivals.
 * @param latitude - WGS84 latitude of the search centre.
 * @param longitude - WGS84 longitude of the search centre.
 * @param enabled - When false, the query does not run.
 */
export function useNearby(
  latitude: number,
  longitude: number,
  enabled = true,
) {
  return useQuery<ApiEnvelope<NearbyData>>({
    queryKey: ["nearby", latitude, longitude],
    queryFn: ({ signal }) =>
      api.nearby({ latitude, longitude, radius: 2000 }, signal),
    enabled,
    staleTime: 5 * 60_000,
  });
}

/**
 * Searches OneMap for an address after the query reaches three characters.
 * @param query - Address or postal search text.
 */
export function usePlaceSearch(query: string) {
  return useQuery<ApiEnvelope<SearchPlace[]>>({
    queryKey: ["nearby", "search", query],
    queryFn: ({ signal }) => api.searchPlaces(query, signal),
    enabled: query.trim().length >= 3,
    staleTime: 10 * 60_000,
  });
}

/**
 * Loads the dataset assistant setting without performing a search.
 * @returns The query state for the assistant setting.
 * @example
 * ```ts
 * const { data } = useDatasetAssistantStatus();
 * ```
 */
export function useDatasetAssistantStatus() {
  return useQuery({
    queryKey: ["datasets", "assistant-status"],
    queryFn: ({ signal }) => api.datasetAssistantStatus(signal),
    retry: false,
  });
}

/**
 * Loads metadata pages for one explicit search submission. A new session isolates old results,
 * even when the query and mode match. Assisted searches never retry or refetch automatically.
 * @param session - Unique key for this submission and explorer instance.
 * @param request - Submitted search input, or null until the user submits.
 * @returns The paginated query and a function to cancel the current page request.
 * @example
 * ```ts
 * const { search, cancel } = useDatasetSearch("workspace:1", { query: "parks", mode: "keyword" });
 * ```
 */
export function useDatasetSearch(
  session: string,
  request: Omit<DatasetSearchRequest, "page"> | null,
) {
  const queryClient = useQueryClient();
  const queryKey = ["datasets", "search", session] as const;
  const search = useInfiniteQuery({
    queryKey,
    enabled: request !== null,
    queryFn: async ({ signal, pageParam }) => {
      if (!request) throw new Error("Submit a dataset search first.");
      return (await api.searchDatasets({ ...request, page: pageParam }, signal)).data;
    },
    initialPageParam: 1,
    getNextPageParam: (lastPage, _pages, lastPageParam) => {
      const { next_page: nextPage, status } = lastPage;
      return status === "ok" && nextPage !== null && Number.isInteger(nextPage)
        && nextPage > lastPageParam ? nextPage : undefined;
    },
    staleTime: Infinity,
    gcTime: 0,
    retry: false,
    refetchOnWindowFocus: false,
    refetchOnReconnect: false,
  });

  return {
    search,
    cancel: () => queryClient.cancelQueries({ queryKey, exact: true }),
  };
}

/**
 * Loads a preview only after the user selects its dataset.
 * @param datasetId - Selected Data.gov.sg identifier, or null before selection.
 * @returns The selected dataset's preview query.
 * @example
 * ```ts
 * const preview = useDatasetPreview(selectedDataset?.dataset_id ?? null);
 * ```
 */
export function useDatasetPreview(datasetId: string | null) {
  return useQuery({
    queryKey: ["datasets", "preview", datasetId],
    enabled: datasetId !== null,
    queryFn: async ({ signal }) => {
      if (datasetId === null) throw new Error("Select a dataset first.");
      return (await api.datasetPreview(datasetId, signal)).data;
    },
    staleTime: 5 * 60_000,
    retry: false,
  });
}
