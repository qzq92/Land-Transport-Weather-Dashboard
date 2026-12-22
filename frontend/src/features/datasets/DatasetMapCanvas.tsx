import { useEffect } from "react";
import { circleMarker, geoJSON } from "leaflet";
import type { FeatureCollection } from "geojson";
import { MapContainer, TileLayer, useMap } from "react-leaflet";
import { SINGAPORE_MAP_CENTRE } from "../../utils/map";

const MAP_ACCENT = "#35c9ff";
const SINGAPORE_ZOOM = 11;
const MAX_FIT_ZOOM = 15;

/** Rebuilds the Leaflet layer when its validated, filtered GeoJSON features change. */
function PreviewLayer({ features }: Readonly<{ features: FeatureCollection }>) {
  const map = useMap();
  useEffect(() => {
    const layer = geoJSON(features, {
      style: { color: MAP_ACCENT, weight: 2, fillOpacity: 0.25 },
      pointToLayer: (_feature, position) => circleMarker(position, {
        radius: 6,
        color: MAP_ACCENT,
        fillOpacity: 0.75,
        weight: 2,
      }),
    }).addTo(map);
    const bounds = layer.getBounds();
    if (bounds.isValid()) map.fitBounds(bounds, { maxZoom: MAX_FIT_ZOOM, padding: [20, 20], animate: false });
    return () => {
      layer.remove();
    };
  }, [features, map]);
  return null;
}

/** Renders a OneMap base map with an optional GeoJSON preview layer. */
export function DatasetMapCanvas({ label, features }: Readonly<{
  label: string;
  features?: FeatureCollection;
}>) {
  return (
    <div className="map-frame dataset-map-frame" role="region" aria-label={label}>
      <MapContainer center={SINGAPORE_MAP_CENTRE} zoom={SINGAPORE_ZOOM} className="map"
        minZoom={2} maxZoom={18} scrollWheelZoom={false}>
        <TileLayer
          attribution='Map data © <a href="https://www.onemap.gov.sg/">OneMap</a>, Singapore Land Authority'
          url="https://www.onemap.gov.sg/maps/tiles/Night/{z}/{x}/{y}.png"
        />
        {features && <PreviewLayer features={features} />}
      </MapContainer>
    </div>
  );
}
