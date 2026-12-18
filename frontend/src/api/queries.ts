import { useQuery } from "@tanstack/react-query";
import { api } from "./client";
import type {
  ApiEnvelope,
  BusRouteData,
  BusStopLocations,
  BusesData,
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
