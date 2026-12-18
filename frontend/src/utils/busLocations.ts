import type { BusVisit, GeoPoint } from "../api/schema";
import { busTypeLabel, formatBusArrival } from "./busArrival";

/** One reported bus position associated with a stop or route search. */
export interface BusLocationRecord {
  id: string;
  serviceNo: string;
  operator?: string;
  visit: BusVisit;
  stopCode?: string;
  direction?: string;
}

/** A map point carrying the bus identity needed to render its marker. */
export interface BusLocationMapPoint extends GeoPoint {
  serviceNo: string;
  operator?: string;
  direction?: "1" | "2";
}

/**
 * Converts reported bus positions into reusable map points.
 * Invalid coordinates and the provider's 0,0 unavailable-position value are
 * omitted; repeated readings at one coordinate are represented by one marker.
 */
export function busLocationPoints(
  records: BusLocationRecord[],
): BusLocationMapPoint[] {
  const seen = new Set<string>();
  const points: BusLocationMapPoint[] = [];

  for (const record of records) {
    const { latitude, longitude } = record.visit;
    if (
      latitude == null ||
      longitude == null ||
      !Number.isFinite(latitude) ||
      !Number.isFinite(longitude) ||
      (latitude === 0 && longitude === 0)
    ) {
      continue;
    }

    const positionKey = [
      record.serviceNo,
      record.direction ?? "",
      latitude.toFixed(5),
      longitude.toFixed(5),
    ].join(":");
    if (seen.has(positionKey)) continue;
    seen.add(positionKey);

    const typeLabel = busTypeLabel(record.visit.type);
    const direction =
      record.direction === "1" || record.direction === "2"
        ? record.direction
        : undefined;
    points.push({
      id: record.id,
      name: `Bus ${record.serviceNo}`,
      serviceNo: record.serviceNo,
      ...(record.operator ? { operator: record.operator } : {}),
      ...(direction ? { direction } : {}),
      latitude,
      longitude,
      category: "bus-locations",
      value: formatBusArrival(record.visit.minutes),
      detail: [
        typeLabel,
        record.stopCode ? `Reported near stop ${record.stopCode}` : undefined,
      ]
        .filter(Boolean)
        .join(" · ") || "Latest location reported by LTA",
    });
  }

  return points;
}
