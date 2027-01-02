import { useCallback, useEffect, useMemo, useState } from "react";
import { useTrafficSpeedBands, useTransport } from "../../api/queries";
import type { TrafficSpeedBandSegment } from "../../api/schema";
import { DataPanel } from "../../components/DataPanel";
import { MapView } from "../../components/MapView";
import type { MapPath, MapViewportBounds } from "../../components/MapView";
import { AlertList } from "../../components/PageElements";
import { QueryState } from "../../components/QueryState";

const MAP_LAYERS = [
  { category: "taxi", label: "Taxi" },
  { category: "camera", label: "Cameras" },
  { category: "speed-camera", label: "Speed cameras" },
  { category: "incident", label: "Road alerts" },
  { category: "faulty-lights", label: "Faulty traffic lights" },
  { category: "vms", label: "VMS" },
  { category: "structures", label: "Bridges / Underpasses / Flyovers" },
  { category: "traffic-speed-bands", label: "Traffic speed bands" },
] as const;

const FAULTY_LIGHT_CATEGORY_PREFIX = "faulty-light-";
const TRAFFIC_SPEED_BANDS_MIN_ZOOM = 15;
const VIEWPORT_SETTLE_DELAY_MS = 250;
const SPEED_BAND_COLORS: Record<number, string> = {
  1: "#dc2626",
  2: "#ea580c",
  3: "#f97316",
  4: "#facc15",
  5: "#a3e635",
  6: "#4ade80",
  7: "#2dd4bf",
  8: "#38bdf8",
};
const SPEED_BAND_LEGEND = [
  { band: 1, label: "0–9 km/h" },
  { band: 2, label: "10–19 km/h" },
  { band: 3, label: "20–29 km/h" },
  { band: 4, label: "30–39 km/h" },
  { band: 5, label: "40–49 km/h" },
  { band: 6, label: "50–59 km/h" },
  { band: 7, label: "60–69 km/h" },
  { band: 8, label: "70+ km/h" },
] as const;

interface SpeedBandViewport extends MapViewportBounds {
  zoom: number;
}

/** Converts one API road segment into a colored Leaflet polyline. */
function trafficSpeedBandPath(segment: TrafficSpeedBandSegment): MapPath {
  return {
    id: `traffic-speed-band-${segment.link_id}`,
    color: SPEED_BAND_COLORS[segment.speed_band] ?? SPEED_BAND_COLORS[1],
    positions: [
      [segment.start_lat, segment.start_lon],
      [segment.end_lat, segment.end_lon],
    ],
    name: segment.road_name,
    detail: `Band ${segment.speed_band} · ${segment.minimum_speed}–${segment.maximum_speed} km/h`,
  };
}

function mapLayerCategory(category?: string): string {
  if (category?.startsWith(FAULTY_LIGHT_CATEGORY_PREFIX)) {
    return "faulty-lights";
  }
  return category ?? "";
}

/** Road transport metrics, incidents, fault lights, and related map layers. */
export default function TransportPage() {
  const query = useTransport();
  const data = query.data?.data;
  const [viewport, setViewport] = useState<SpeedBandViewport | null>(null);
  const [settledViewport, setSettledViewport] =
    useState<SpeedBandViewport | null>(null);
  const [activeLayers, setActiveLayers] = useState<Set<string>>(
    () => new Set(["camera", "incident", "faulty-lights"]),
  );
  const showStructures = activeLayers.has("structures");
  const showTrafficSpeedBands = activeLayers.has("traffic-speed-bands");
  const currentZoom = viewport?.zoom ?? 13;
  const viewportSettled = viewport !== null && settledViewport === viewport;
  const speedBandsEnabled =
    showTrafficSpeedBands
    && currentZoom >= TRAFFIC_SPEED_BANDS_MIN_ZOOM
    && viewportSettled;
  const speedBandQuery = useTrafficSpeedBands(
    speedBandsEnabled,
    settledViewport ?? undefined,
  );
  const trafficSpeedBandPaths = useMemo(
    () =>
      (speedBandQuery.data?.data.segments ?? []).map(trafficSpeedBandPath),
    [speedBandQuery.data],
  );

  /** Toggles one transport map layer on or off. */
  const toggleLayer = (category: string) => {
    setActiveLayers((current) => {
      const next = new Set(current);
      if (next.has(category)) next.delete(category);
      else next.add(category);
      return next;
    });
  };

  const handleViewportChange = useCallback(
    (
      _centre: [number, number],
      zoom: number,
      bounds: MapViewportBounds,
    ) => {
      setViewport({ ...bounds, zoom });
    },
    [],
  );

  useEffect(() => {
    if (!viewport) return;
    const timer = window.setTimeout(
      () => setSettledViewport(viewport),
      VIEWPORT_SETTLE_DELAY_MS,
    );
    return () => window.clearTimeout(timer);
  }, [viewport]);

  return (
    <>
      <QueryState
        loading={query.isPending}
        error={query.error}
        fetching={query.isFetching}
        meta={query.data?.meta}
        onRetry={() => void query.refetch()}
      >
        {data && (
          <div className="transport-operations-layout">
            <aside className="transport-operations-rail">
              <DataPanel title="Network summary" eyebrow="Live counts">
                <div className="transport-metric-grid">
                  {(data.metrics ?? []).map((metric) => (
                    <article
                      className={`transport-metric-tile metric-${metric.status ?? "neutral"}`}
                      key={metric.id}
                    >
                      <span>{metric.label}</span>
                      <strong>
                        {metric.value}
                        {metric.unit && <small>{metric.unit}</small>}
                      </strong>
                    </article>
                  ))}
                </div>
              </DataPanel>
              <DataPanel
                title="Road advisories"
                eyebrow="Current incidents"
                className="transport-incidents-panel"
              >
                <div
                  className="road-advisories-scroll"
                  role="region"
                  aria-label="Road advisories list"
                  tabIndex={0}
                >
                  <AlertList alerts={data.incidents ?? []} />
                </div>
              </DataPanel>
            </aside>
            <DataPanel
              title="Road network map"
              eyebrow="Islandwide operations"
              className="transport-map-card"
            >
              <div className="transport-layer-chips" aria-label="Map layers">
                {MAP_LAYERS.map((layer) => {
                  const isActive = activeLayers.has(layer.category);
                  return (
                    <button
                      aria-pressed={isActive}
                      className={`layer-${layer.category}${isActive ? " is-active" : ""}`}
                      key={layer.category}
                      onClick={() => toggleLayer(layer.category)}
                      type="button"
                    >
                      {layer.label}
                    </button>
                  );
                })}
              </div>
              {showTrafficSpeedBands ? (
                <div className="traffic-speed-band-panel">
                  {currentZoom < TRAFFIC_SPEED_BANDS_MIN_ZOOM ? (
                    <p className="traffic-speed-band-message" role="status">
                      Zoom to level {TRAFFIC_SPEED_BANDS_MIN_ZOOM} or closer to
                      view traffic speed bands.
                    </p>
                  ) : (
                    <>
                      <ul
                        aria-label="Traffic speed band legend"
                        className="traffic-speed-band-legend"
                      >
                        {SPEED_BAND_LEGEND.map((item) => (
                          <li key={item.band}>
                            <span
                              aria-hidden="true"
                              className="traffic-speed-band-swatch"
                              style={{
                                backgroundColor: SPEED_BAND_COLORS[item.band],
                              }}
                            />
                            {item.label}
                          </li>
                        ))}
                      </ul>
                      {!viewportSettled ? (
                        <p className="traffic-speed-band-message" role="status">
                          Updating traffic speed bands for the map view…
                        </p>
                      ) : null}
                      {speedBandQuery.isFetching ? (
                        <p className="traffic-speed-band-message" role="status">
                          Loading traffic speed bands…
                        </p>
                      ) : null}
                      {speedBandQuery.error ? (
                        <div
                          className="traffic-speed-band-error"
                          role="alert"
                        >
                          <span>
                            Traffic speed bands are unavailable right now.
                          </span>
                          <button
                            onClick={() => void speedBandQuery.refetch()}
                            type="button"
                          >
                            Retry
                          </button>
                        </div>
                      ) : null}
                    </>
                  )}
                </div>
              ) : null}
              <MapView
                points={(data.points ?? []).filter((point) =>
                  activeLayers.has(mapLayerCategory(point.category)),
                )}
                paths={
                  speedBandsEnabled && speedBandQuery.data
                    ? trafficSpeedBandPaths
                    : []
                }
                polygons={
                  showStructures
                    ? (data.structures ?? []).map((structure) => ({
                        id: structure.id,
                        name: structure.name,
                        structureType: structure.structure_type,
                        polygons: structure.polygons,
                      }))
                    : []
                }
                height={610}
                onViewportChange={handleViewportChange}
              />
            </DataPanel>
            <aside className="transport-right-rail">
              <DataPanel title="Rail advisories" eyebrow="MRT and LRT">
                <AlertList alerts={data.train_status ?? []} />
              </DataPanel>
            </aside>
          </div>
        )}
      </QueryState>
    </>
  );
}
