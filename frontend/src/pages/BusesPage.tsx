import { type FormEvent, useMemo, useState } from "react";
import { useBusLocations, useBusRoute, useBuses } from "../api/queries";
import type { BusArrival, GeoPoint } from "../api/schema";
import {
  BusArrivalChip,
  WheelchairIcon,
} from "../components/BusArrivalIndicators";
import { BusArrivalQueue } from "../components/BusArrivalQueue";
import { BusRouteDirectionCard } from "../components/BusRouteDirectionCard";
import { BusServiceNumber } from "../components/BusServiceNumber";
import { MapView, type NumberedMapPoint } from "../components/MapView";
import { EmptyState, QueryState } from "../components/QueryState";
import { TransitSubnav } from "../components/TransitSubnav";
import { formatBusArrival } from "../utils/busArrival";
import { busLocationPoints } from "../utils/busLocations";

/** Builds a sort key from a service number's leading digits. */
function serviceRank(serviceNo: string): [number, string] {
  const match = /^(\d+)/.exec(serviceNo);
  return [match ? Number(match[1]) : Number.MAX_SAFE_INTEGER, serviceNo];
}

/** Returns the earliest predicted arrival across the next three buses. */
function soonestMinutes(arrival: BusArrival): number {
  const minutes = arrival.visits
    .map((visit) => visit.minutes)
    .filter((value): value is number => value !== null);
  return minutes.length ? Math.min(...minutes) : Number.POSITIVE_INFINITY;
}

/** Colors route-stop markers by their service direction. */
function routePointCategory(direction: string): string {
  if (direction === "1") return "bus-route-direction-1";
  if (direction === "2") return "bus-route-direction-2";
  return "bus-route-stops";
}

/** Formats the API fetch time shown above the arrival board. */
function updatedLabel(fetchedAt: string | undefined): string {
  if (!fetchedAt) return "";
  const date = new Date(fetchedAt);
  if (Number.isNaN(date.getTime())) return "";
  return `Updated ${date.toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
  })}`;
}

/** Bus stop arrivals, service routes, and an optional island-wide stop map. */
export default function BusesPage() {
  const [draftStop, setDraftStop] = useState("");
  const [draftService, setDraftService] = useState("");
  const [stopCode, setStopCode] = useState("");
  const [routeService, setRouteService] = useState("");
  const [serviceFilter, setServiceFilter] = useState("");
  const [sortMode, setSortMode] = useState<"soonest" | "service">("soonest");
  const [showStops, setShowStops] = useState(false);
  const arrivalsQuery = useBuses(stopCode);
  const locationsQuery = useBusLocations(showStops);
  const routeQuery = useBusRoute(routeService);
  const arrivals = arrivalsQuery.data?.data;
  const route = routeQuery.data?.data;

  const displayedArrivals = useMemo(() => {
    const filter = serviceFilter.trim().toLowerCase();
    const rows = (arrivals?.arrivals ?? []).filter(
      (arrival) =>
        !filter || arrival.service_no.toLowerCase().includes(filter),
    );
    return [...rows].sort((left, right) => {
      const [leftRank, leftName] = serviceRank(left.service_no);
      const [rightRank, rightName] = serviceRank(right.service_no);
      if (sortMode === "service") {
        return leftRank - rightRank || leftName.localeCompare(rightName);
      }
      return (
        soonestMinutes(left) - soonestMinutes(right) ||
        leftRank - rightRank ||
        leftName.localeCompare(rightName)
      );
    });
  }, [arrivals?.arrivals, serviceFilter, sortMode]);

  const stopPoints = useMemo<GeoPoint[]>(
    () =>
      (locationsQuery.data?.data.stops ?? []).map((stop) => ({
        id: stop.code,
        name: stop.road ? `${stop.name} · ${stop.road}` : stop.name,
        latitude: stop.latitude ?? Number.NaN,
        longitude: stop.longitude ?? Number.NaN,
        category: "bus-stops",
        detail: stop.code,
      })),
    [locationsQuery.data?.data.stops],
  );

  const routePoints = useMemo<NumberedMapPoint[]>(() => {
    return (route?.directions ?? []).flatMap((direction) =>
      direction.stops.flatMap((stop, index) =>
        stop.latitude != null && stop.longitude != null
          ? [
              {
                id: `route-${direction.direction}-${stop.code}`,
                name: stop.name,
                markerLabel: String(index + 1),
                latitude: stop.latitude,
                longitude: stop.longitude,
                category: routePointCategory(direction.direction),
                value: formatBusArrival(stop.next_arrival_minutes),
                detail: `Bus stop ${stop.code}`,
              },
            ]
          : [],
      ),
    );
  }, [route]);

  const stopBusPoints = useMemo(
    () =>
      busLocationPoints(
        displayedArrivals.flatMap((arrival) =>
          arrival.visits.map((visit, index) => ({
            id: `bus-stop-${stopCode}-${arrival.service_no}-${index}`,
            serviceNo: arrival.service_no,
            operator: arrival.operator,
            visit,
            stopCode,
          })),
        ),
      ),
    [displayedArrivals, stopCode],
  );

  const routeBusPoints = useMemo(
    () =>
      busLocationPoints(
        (route?.directions ?? []).flatMap((direction) =>
          direction.stops.flatMap((stop) => {
            const visits = stop.reported_buses?.length
              ? stop.reported_buses
              : stop.next_arrival
                ? [stop.next_arrival]
                : [];
            return visits.map((visit, index) => ({
              id: `bus-route-${route?.service_no}-${direction.direction}-${stop.code}-${index}`,
              serviceNo: route?.service_no ?? routeService,
              operator: direction.operator,
              visit,
              stopCode: stop.code,
              direction: direction.direction,
            }));
          }),
        ),
      ),
    [route, routeService],
  );

  const relevantBusPoints = routeService ? routeBusPoints : stopBusPoints;
  const mapPoints = [
    ...(showStops ? stopPoints : []),
    ...routePoints,
    ...relevantBusPoints,
  ];
  const searchedStopCentre =
    arrivals?.stop?.latitude != null &&
    arrivals.stop.longitude != null
      ? ([arrivals.stop.latitude, arrivals.stop.longitude] as [number, number])
      : undefined;
  const searchedRouteCentre = useMemo<[number, number] | undefined>(() => {
    const positions = (route?.directions ?? []).flatMap((direction) =>
      direction.stops.flatMap((stop) =>
        stop.latitude != null && stop.longitude != null
          ? [[stop.latitude, stop.longitude] as [number, number]]
          : [],
      ),
    );
    if (positions.length === 0) return undefined;
    const total = positions.reduce<[number, number]>(
      ([latitude, longitude], position) => [
        latitude + position[0],
        longitude + position[1],
      ],
      [0, 0],
    );
    return [total[0] / positions.length, total[1] / positions.length];
  }, [route]);

  /** Validates and loads arrivals for the entered five-digit stop code. */
  function searchStop(event: FormEvent) {
    event.preventDefault();
    const nextStop = draftStop.trim();
    if (!/^\d{5}$/.test(nextStop)) return;
    setStopCode(nextStop);
    setRouteService("");
    setDraftService("");
  }

  /** Validates and loads the ordered route for one service number. */
  function searchRoute(event: FormEvent) {
    event.preventDefault();
    const nextService = draftService.trim();
    if (!/^[A-Za-z0-9]{1,4}$/.test(nextService)) return;
    setRouteService(nextService);
    setStopCode("");
    setDraftStop("");
  }

  /** Loads arrivals when a bus-stop marker is selected on the map. */
  function selectStop(point: GeoPoint) {
    const code = typeof point.detail === "string" ? point.detail : point.id;
    if (point.category !== "bus-stops" || !/^\d{5}$/.test(code)) return;
    setDraftStop(code);
    setStopCode(code);
    setRouteService("");
    setDraftService("");
  }

  const stopTitle = arrivals?.stop
    ? arrivals.stop.name.startsWith("Bus stop ")
      ? arrivals.stop.name
      : `${arrivals.stop.name} (${arrivals.stop.code})`
    : "Bus stop";

  return (
    <>
      <TransitSubnav />
      <div className="bus-operations-layout">
        <section
          className={`bus-panel${routeService ? " is-route-view" : ""}`}
          aria-label="Bus search"
        >
          <div className="bus-search-header">
            <form onSubmit={searchStop}>
              <p>Bus Arrival Timings</p>
              <div className="bus-search-row">
                <label className="sr-only" htmlFor="bus-stop-code">
                  Bus stop code
                </label>
                <input
                  id="bus-stop-code"
                  value={draftStop}
                  onChange={(event) => setDraftStop(event.target.value)}
                  inputMode="numeric"
                  pattern="\d{5}"
                  maxLength={5}
                  placeholder="Enter bus stop code"
                />
                <button
                  type="submit"
                  aria-label="Search bus stop"
                  disabled={!/^\d{5}$/.test(draftStop.trim())}
                >
                  Search
                </button>
              </div>
            </form>
            <form onSubmit={searchRoute}>
              <p>Bus Service Routes</p>
              <div className="bus-search-row">
                <label className="sr-only" htmlFor="bus-service-no">
                  Service number
                </label>
                <input
                  id="bus-service-no"
                  value={draftService}
                  onChange={(event) => setDraftService(event.target.value)}
                  maxLength={4}
                  placeholder="Enter service number (e.g. 21, 23A, CT8)"
                />
                <button
                  type="submit"
                  aria-label="Search bus service"
                  disabled={!/^[A-Za-z0-9]{1,4}$/.test(draftService.trim())}
                >
                  Search
                </button>
              </div>
            </form>
          </div>

          {routeService ? (
            <div className="bus-route-results">
              <QueryState
                loading={routeQuery.isPending}
                error={routeQuery.error}
                fetching={routeQuery.isFetching}
                meta={routeQuery.data?.meta}
                onRetry={() => void routeQuery.refetch()}
              >
                {route?.directions.length ? (
                  <div className="bus-route-list">
                    {route.directions.map((direction) => (
                      <BusRouteDirectionCard
                        direction={direction}
                        key={direction.direction}
                        serviceNo={route.service_no}
                      />
                    ))}
                  </div>
                ) : (
                  <EmptyState>No route was found for this service.</EmptyState>
                )}
              </QueryState>
            </div>
          ) : (
            <>
              <div className="bus-arrival-toolbar">
                <fieldset>
                  <legend className="sr-only">Sort arrivals</legend>
                  <label>
                    <input
                      type="radio"
                      name="bus-sort"
                      checked={sortMode === "soonest"}
                      onChange={() => setSortMode("soonest")}
                    />
                    Soonest
                  </label>
                  <label>
                    <input
                      type="radio"
                      name="bus-sort"
                      checked={sortMode === "service"}
                      onChange={() => setSortMode("service")}
                    />
                    Service no.
                  </label>
                </fieldset>
                <label>
                  <span className="sr-only">Filter service</span>
                  <input
                    value={serviceFilter}
                    onChange={(event) => setServiceFilter(event.target.value)}
                    placeholder="Filter service (e.g. 12)"
                  />
                </label>
              </div>
              {stopCode ? (
                <QueryState
                  loading={arrivalsQuery.isPending}
                  error={arrivalsQuery.error}
                  fetching={arrivalsQuery.isFetching}
                  meta={arrivalsQuery.data?.meta}
                  onRetry={() => void arrivalsQuery.refetch()}
                >
                  <div className="bus-arrival-board">
                    <header>
                      <div>
                        <div className="bus-arrival-heading">
                          <p>Stop arrivals</p>
                          <span className="wheelchair-arrival-legend">
                            <WheelchairIcon accessible decorative />
                            Wheelchair accessible
                          </span>
                        </div>
                        <h2>{stopTitle}</h2>
                      </div>
                      <span>{updatedLabel(arrivalsQuery.data?.meta?.fetched_at)}</span>
                    </header>
                    {displayedArrivals.length ? (
                      <>
                        <BusArrivalQueue arrivals={displayedArrivals} />
                        <div className="bus-arrival-list">
                          {displayedArrivals.map((arrival) => (
                            <article
                              className="bus-arrival-row"
                              key={arrival.service_no}
                            >
                              <BusServiceNumber
                                operator={arrival.operator}
                                serviceNo={arrival.service_no}
                              />
                              <div>
                                <p>
                                  {arrival.destination
                                    ? `Towards ${arrival.destination}`
                                    : "Next buses"}
                                </p>
                              </div>
                              <div className="bus-time-chips">
                                {arrival.visits.map((visit, index) => (
                                  <BusArrivalChip
                                    key={`${arrival.service_no}-${index}`}
                                    visit={visit}
                                  />
                                ))}
                              </div>
                            </article>
                          ))}
                        </div>
                      </>
                    ) : (
                      <EmptyState>No matching arrivals were reported.</EmptyState>
                    )}
                  </div>
                </QueryState>
              ) : (
                <EmptyState>Search for a bus stop to see arrivals.</EmptyState>
              )}
            </>
          )}
        </section>
        <section className="bus-map-panel" aria-label="Bus map">
          <div className="dashboard-map-controls" aria-label="Bus stop map layers">
            <button
              type="button"
              aria-pressed={showStops}
              className={`layer-bus-stops${showStops ? " is-active" : ""}`}
              onClick={() => setShowStops((current) => !current)}
            >
              {locationsQuery.isFetching && showStops
                ? "Loading bus stops…"
                : showStops
                  ? "Hide All Singapore Bus Stops"
                  : "Show All Singapore Bus Stops"}
            </button>
            {showStops && locationsQuery.error && (
              <p className="bus-map-note" role="status">
                Bus stop locations are unavailable.
              </p>
            )}
          </div>
          {routeService && route?.directions.length ? (
            <div className="bus-direction-legend" aria-label="Direction marker colors">
              {route.directions.map((direction) => (
                <span
                  className="bus-direction-legend-item"
                  data-direction={direction.direction}
                  key={direction.direction}
                >
                  <span aria-hidden="true" />
                  Direction {direction.direction}
                </span>
              ))}
            </div>
          ) : null}
          {relevantBusPoints.length > 0 && (
            <p className="bus-location-legend">
              Bus locations are latest LTA reports; this view refreshes every{" "}
              {routeService ? "2 minutes" : "30 seconds"}.
            </p>
          )}
          <MapView
            points={mapPoints}
            centre={
              searchedStopCentre ??
              searchedRouteCentre ?? [1.3521, 103.8198]
            }
            zoom={stopCode ? 14 : routeService ? 12 : 13}
            height={720}
            ariaLabel="Bus arrivals map"
            onSelect={selectStop}
            permanentLabelCategories={[
              "bus-route-direction-1",
              "bus-route-direction-2",
              "bus-route-stops",
            ]}
          />
        </section>
      </div>
    </>
  );
}
