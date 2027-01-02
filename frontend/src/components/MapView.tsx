import { useEffect, useRef, useState } from "react";
import type { ReactNode } from "react";
import {
  CircleMarker,
  ImageOverlay,
  MapContainer,
  Marker,
  Polyline,
  Polygon,
  Popup,
  TileLayer,
  Tooltip,
  useMap,
} from "react-leaflet";
import { divIcon } from "leaflet";
import type { LatLngBoundsExpression, LatLngExpression } from "leaflet";
import { getBusOperatorConfig } from "../config/busOperators";
import type { GeoPoint } from "../api/schema";
import { resolveMapCentre, SINGAPORE_MAP_BOUNDS } from "../utils/map";
import type { BusLocationMapPoint } from "../utils/busLocations";

/**
 * A polyline path rendered on the Leaflet map.
 *
 * @example
 * ```ts
 * const path: MapPath = {
 *   id: "road-link-1",
 *   color: "#f97316",
 *   positions: [[1.3, 103.8], [1.31, 103.81]],
 *   name: "Example Road",
 * };
 * ```
 */
export interface MapPath {
  id: string;
  color: string;
  positions: [number, number][];
  name?: string;
  detail?: string;
}

/**
 * Geographic edges reported after the Leaflet viewport settles.
 *
 * @example
 * ```ts
 * const bounds: MapViewportBounds = {
 *   south: 1.3, west: 103.8, north: 1.34, east: 103.85,
 * };
 * ```
 */
export interface MapViewportBounds {
  south: number;
  west: number;
  north: number;
  east: number;
}

/** A polygonal map feature rendered as one or more rings. */
export interface MapPolygon {
  id: string;
  name: string;
  structureType?: string;
  polygons: [number, number][][];
}

/** A route-stop marker with its per-direction sequence number. */
export interface NumberedMapPoint extends GeoPoint {
  markerLabel: string;
}

interface MapViewProps {
  points: (GeoPoint | BusLocationMapPoint | NumberedMapPoint)[];
  paths?: MapPath[];
  polygons?: MapPolygon[];
  maxBounds?: LatLngBoundsExpression;
  imageOverlay?: {
    url: string;
    bounds: LatLngBoundsExpression;
    opacity?: number;
  };
  centre?: [number, number];
  zoom?: number;
  height?: number;
  ariaLabel?: string;
  onSelect?: (point: GeoPoint) => void;
  renderPopup?: (point: GeoPoint) => ReactNode | undefined;
  onViewportChange?: (
    centre: [number, number],
    zoom: number,
    bounds: MapViewportBounds,
  ) => void;
  permanentLabelCategories?: string[];
}

const categoryColours: Record<string, string> = {
  weather: "#35c9ff",
  "air-temperature": "#3dd68c",
  rainfall: "#f0a05a",
  "relative-humidity": "#5dcaa5",
  "wind-speed": "#6cb6ff",
  lightning: "#f5d76e",
  flood: "#ff6b6b",
  wbgt: "#ff9f43",
  psi: "#f5d76e",
  incident: "#ff6b6b",
  camera: "#c69cff",
  "speed-camera": "#ff9f43",
  "faulty-light-blackout": "#ff453a",
  "faulty-light-flashing-yellow": "#ffd60a",
  "faulty-light-other": "#ff9f43",
  transit: "#52e0a1",
  environment: "#f5d76e",
  taxi: "#ffd166",
  vms: "#d1d5db",
  search: "#f8fafc",
  "bus-stops": "#35c9ff",
  "bus-route-stops": "#c69cff",
  "bus-route-direction-1": "#ff6b6b",
  "bus-route-direction-2": "#ff9f43",
  "bus-locations": "#ff9f43",
  "taxi-stands": "#ffd166",
  "mrt-stations": "#ff6b6b",
  carparks: "#f5d76e",
  "bicycle-parking": "#52e0a1",
  "ev-charging": "#c69cff",
  parks: "#3dd68c",
  "sports-fields": "#8dff6a",
  "recycling-bins": "#6cb6ff",
  "hawker-centres": "#d946ef",
};

function escapeHtml(value: string): string {
  return value.replace(/[&<>"']/g, (character) => {
    const entities: Record<string, string> = {
      "&": "&amp;",
      "<": "&lt;",
      ">": "&gt;",
      '"': "&quot;",
      "'": "&#39;",
    };
    return entities[character] ?? character;
  });
}

function isBusLocationPoint(
  point: GeoPoint | BusLocationMapPoint,
): point is BusLocationMapPoint {
  return point.category === "bus-locations" && "serviceNo" in point;
}

function busLocationIcon(point: BusLocationMapPoint) {
  const operator = getBusOperatorConfig(point.operator);
  const direction =
    point.direction === "1" || point.direction === "2"
      ? point.direction
      : undefined;
  return divIcon({
    className: "bus-location-div-icon",
    html: `
      <span
        class="bus-location-marker"
        ${direction ? `data-direction="${direction}"` : ""}
      >
        <span class="bus-location-marker__vehicle" aria-hidden="true">
          <svg viewBox="0 0 24 24" focusable="false">
            <path d="M12 2c-4.42 0-8 .5-8 4v10c0 1.1.9 2 2 2v2h2v-2h8v2h2v-2c1.1 0 2-.9 2-2V6c0-3.5-3.58-4-8-4Zm-5.5 14A1.5 1.5 0 1 1 6.5 13a1.5 1.5 0 0 1 0 3Zm11 0a1.5 1.5 0 1 1 0-3 1.5 1.5 0 0 1 0 3ZM18 11H6V6h12v5Z"/>
          </svg>
        </span>
        <span
          class="bus-location-marker__service"
          style="background-color:${operator.brandColor};color:${operator.textColor}"
        >${escapeHtml(point.serviceNo)}</span>
      </span>
    `,
    iconSize: [68, 34],
    iconAnchor: [34, 17],
    popupAnchor: [0, -17],
  });
}

function diseaseClusterIcon(category: "zika" | "dengue") {
  const label = category === "zika" ? "Z" : "D";
  return divIcon({
    className: "disease-cluster-div-icon",
    html: `
      <span class="disease-cluster-marker disease-cluster-marker--${category}">
        <span>${label}</span>
      </span>
    `,
    iconSize: [32, 32],
    iconAnchor: [16, 16],
    popupAnchor: [0, -16],
  });
}

/** Normalizes a Leaflet centre to a `[latitude, longitude]` tuple. */
function latLngTuple(centre: LatLngExpression): [number, number] {
  if (Array.isArray(centre)) {
    return [centre[0], centre[1]];
  }
  return [centre.lat, centre.lng];
}

/** Pans the map when the parent `centre` prop changes without resetting wheel zoom. */
function MapViewport({
  centre,
  zoom,
  onViewportChange,
}: {
  centre: LatLngExpression;
  zoom: number;
  onViewportChange?: (
    centre: [number, number],
    zoom: number,
    bounds: MapViewportBounds,
  ) => void;
}) {
  const map = useMap();
  const [latitude, longitude] = latLngTuple(centre);
  const programmedCentre = useRef<[number, number] | null>(null);
  const viewportCallback = useRef(onViewportChange);
  useEffect(() => {
    viewportCallback.current = onViewportChange;
  }, [onViewportChange]);
  useEffect(() => {
    map.invalidateSize();
    const previous = programmedCentre.current;
    const centreChanged =
      previous === null
      || previous[0] !== latitude
      || previous[1] !== longitude;
    programmedCentre.current = [latitude, longitude];
    if (!centreChanged) {
      return;
    }
    map.setView([latitude, longitude], zoom);
  }, [latitude, longitude, map, zoom]);
  useEffect(() => {
    const updateViewport = () => {
      const callback = viewportCallback.current;
      if (!callback) return;
      const currentCentre = map.getCenter();
      const currentBounds = map.getBounds();
      callback(
        [currentCentre.lat, currentCentre.lng],
        map.getZoom(),
        {
          south: currentBounds.getSouth(),
          west: currentBounds.getWest(),
          north: currentBounds.getNorth(),
          east: currentBounds.getEast(),
        },
      );
    };
    map.on("moveend", updateViewport);
    updateViewport();
    return () => {
      map.off("moveend", updateViewport);
    };
  }, [map]);
  return null;
}

/** Displays the current Leaflet zoom level over the map. */
function MapZoomLegend() {
  const map = useMap();
  const [zoom, setZoom] = useState(() => map.getZoom());
  useEffect(() => {
    const updateZoom = () => setZoom(map.getZoom());
    map.on("zoomend", updateZoom);
    return () => {
      map.off("zoomend", updateZoom);
    };
  }, [map]);
  return <div className="map-zoom-legend">Zoom level: {zoom}</div>;
}

/**
 * Renders geographic points, optional paths, and an optional map viewport.
 * The mouse wheel zooms the map; programmatic recentring only runs when the
 * `centre` prop changes so layer toggles and data refreshes keep the view.
 */
export function MapView({
  points,
  paths = [],
  polygons = [],
  imageOverlay,
  centre,
  zoom = 13,
  maxBounds = SINGAPORE_MAP_BOUNDS,
  height = 440,
  ariaLabel = "Interactive Singapore map",
  onSelect,
  renderPopup,
  onViewportChange,
  permanentLabelCategories,
}: MapViewProps) {
  const validPoints = points.filter(
    (point) =>
      Number.isFinite(point.latitude) && Number.isFinite(point.longitude),
  );
  const mapCentre: LatLngExpression = resolveMapCentre(centre);

  return (
    <div
      className="map-frame"
      style={{ height }}
      role="region"
      aria-label={ariaLabel}
    >
      <MapContainer
        center={mapCentre}
        zoom={zoom}
        maxBounds={maxBounds}
        maxBoundsViscosity={1}
        minZoom={11}
        maxZoom={18}
        scrollWheelZoom={true}
        className="map"
      >
        <MapViewport
          centre={mapCentre}
          zoom={zoom}
          onViewportChange={onViewportChange}
        />
        <MapZoomLegend />
        <TileLayer
          attribution='Map data © <a href="https://www.onemap.gov.sg/">OneMap</a>, Singapore Land Authority'
          url="https://www.onemap.gov.sg/maps/tiles/Night/{z}/{x}/{y}.png"
        />
        {imageOverlay ? (
          <ImageOverlay
            url={imageOverlay.url}
            bounds={imageOverlay.bounds}
            opacity={imageOverlay.opacity ?? 0.8}
          />
        ) : null}
        {paths.map((path) => (
          <Polyline
            key={path.id}
            positions={path.positions}
            pathOptions={{ color: path.color, weight: 4, opacity: 0.9 }}
          >
            {path.name && <Tooltip>{path.name}</Tooltip>}
            {path.name || path.detail ? (
              <Popup>
                {path.name && <strong>{path.name}</strong>}
                {path.detail && <p>{path.detail}</p>}
              </Popup>
            ) : null}
          </Polyline>
        ))}
        {polygons.map((polygon) =>
          polygon.polygons.map((ring, index) => (
            <Polygon
              key={`${polygon.id}-${index}`}
              positions={ring}
              pathOptions={{
                color: "#d1d5db",
                fillColor: "#6b7280",
                fillOpacity: 0.3,
                weight: 1,
              }}
            >
              <Tooltip>
                <strong>{polygon.name}</strong>
                {polygon.structureType && ` — ${polygon.structureType}`}
              </Tooltip>
            </Polygon>
          )),
        )}
        {validPoints.map((point) => {
          const popupContent = renderPopup?.(point);
          if (isBusLocationPoint(point)) {
            const operator = getBusOperatorConfig(point.operator);
            return (
              <Marker
                key={point.id}
                position={[point.latitude, point.longitude]}
                icon={busLocationIcon(point)}
                title={`${point.name} · ${operator.name}`}
                eventHandlers={
                  onSelect
                    ? { click: () => onSelect(point) }
                    : undefined
                }
              >
                <Popup>
                  {popupContent ?? (
                    <>
                      <strong>{point.name}</strong>
                      {point.value !== undefined && <p>{point.value}</p>}
                      {point.detail && <p>{point.detail}</p>}
                      <p>{operator.name}</p>
                    </>
                  )}
                </Popup>
              </Marker>
            );
          }

          if (point.category === "zika" || point.category === "dengue") {
            return (
              <Marker
                key={point.id}
                position={[point.latitude, point.longitude]}
                icon={diseaseClusterIcon(point.category)}
                title={`${point.name} · ${point.category} cluster`}
                eventHandlers={
                  onSelect
                    ? { click: () => onSelect(point) }
                    : undefined
                }
              >
                <Popup>
                  {popupContent ?? (
                    <>
                      <strong>{point.name}</strong>
                      {point.value !== undefined && <p>{point.value}</p>}
                      {point.detail && <p>{point.detail}</p>}
                    </>
                  )}
                </Popup>
              </Marker>
            );
          }

          return (
            <CircleMarker
              key={point.id}
              center={[point.latitude, point.longitude]}
              radius={7}
              pathOptions={{
                color: categoryColours[point.category ?? ""] ?? "#35c9ff",
                fillOpacity: 0.75,
                weight: 2,
              }}
              eventHandlers={
                onSelect
                  ? { click: () => onSelect(point) }
                  : undefined
              }
            >
              {permanentLabelCategories?.includes(point.category ?? "") ? (
                <Tooltip direction="top" offset={[0, -8]} permanent>
                  <strong>
                    {"markerLabel" in point ? point.markerLabel : point.name}
                  </strong>
                </Tooltip>
              ) : null}
              <Popup>
                {popupContent ?? (
                  <>
                    <strong>{point.name}</strong>
                    {point.value !== undefined && <p>{point.value}</p>}
                    {point.detail && <p>{point.detail}</p>}
                  </>
                )}
              </Popup>
            </CircleMarker>
          );
        })}
      </MapContainer>
    </div>
  );
}
