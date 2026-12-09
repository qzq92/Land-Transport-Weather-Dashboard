import { useEffect, useRef, useState } from "react";
import {
  CircleMarker,
  ImageOverlay,
  MapContainer,
  Polyline,
  Polygon,
  Popup,
  TileLayer,
  Tooltip,
  useMap,
} from "react-leaflet";
import type { LatLngBoundsExpression, LatLngExpression } from "leaflet";
import type { GeoPoint } from "../api/schema";
import { resolveMapCentre, SINGAPORE_MAP_BOUNDS } from "../utils/map";

/** A polyline path rendered on the Leaflet map. */
export interface MapPath {
  id: string;
  color: string;
  positions: [number, number][];
}

/** A polygonal map feature rendered as one or more rings. */
export interface MapPolygon {
  id: string;
  name: string;
  structureType?: string;
  polygons: [number, number][][];
}

interface MapViewProps {
  points: GeoPoint[];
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
  onViewportChange?: (centre: [number, number], zoom: number) => void;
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
  zika: "#c69cff",
  dengue: "#ff6b6b",
  incident: "#ff6b6b",
  camera: "#c69cff",
  transit: "#52e0a1",
  environment: "#f5d76e",
  taxi: "#ffd166",
  vms: "#d1d5db",
  search: "#f8fafc",
  "bus-stops": "#35c9ff",
  "bus-route-stops": "#c69cff",
  "bus-arrived": "#3dd68c",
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
  onViewportChange?: (centre: [number, number], zoom: number) => void;
}) {
  const map = useMap();
  const [latitude, longitude] = latLngTuple(centre);
  const programmedCentre = useRef<[number, number] | null>(null);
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
    if (!onViewportChange) return;
    const updateViewport = () => {
      const currentCentre = map.getCenter();
      onViewportChange(
        [currentCentre.lat, currentCentre.lng],
        map.getZoom(),
      );
    };
    map.on("moveend", updateViewport);
    return () => {
      map.off("moveend", updateViewport);
    };
  }, [map, onViewportChange]);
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
          />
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
        {validPoints.map((point) => (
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
                <strong>{point.name}</strong>
                {point.value !== undefined && `: ${point.value}`}
              </Tooltip>
            ) : null}
            <Popup>
              <strong>{point.name}</strong>
              {point.value !== undefined && <p>{point.value}</p>}
              {point.detail && <p>{point.detail}</p>}
            </Popup>
          </CircleMarker>
        ))}
      </MapContainer>
    </div>
  );
}
