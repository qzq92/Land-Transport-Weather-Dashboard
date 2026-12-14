import type { BusVisit } from "../api/schema";
import { busTypeLabel, formatBusArrival } from "../utils/busArrival";

const LOAD_LABELS: Record<NonNullable<BusVisit["load"]>, string> = {
  seats: "Seats available",
  standing: "Standing available",
  limited: "Limited standing",
  unknown: "Load unavailable",
};

/** Accessible vehicle-shape icon for an LTA bus type code. */
export function BusTypeIcon({ type }: { type: string | undefined }) {
  const label = busTypeLabel(type);
  if (!label) return null;

  return (
    <svg
      aria-label={label}
      className={`bus-type-icon is-${type?.toLowerCase()}`}
      role="img"
      viewBox="0 0 34 18"
    >
      {type === "BD" ? (
        <>
          <path d="M2 5h12v10H2zM20 5h12v10H20zM14 7h6v6h-6z" />
          <path className="bus-type-window" d="M4 7h8v4H4zM22 7h8v4h-8z" />
        </>
      ) : (
        <>
          <path d={type === "DD" ? "M4 1h26v14H4z" : "M4 5h26v10H4z"} />
          <path
            className="bus-type-window"
            d={type === "DD" ? "M6 3h22v3H6zM6 8h22v3H6z" : "M6 7h22v4H6z"}
          />
        </>
      )}
      <circle cx={type === "BD" ? 7 : 9} cy="15" r="2" />
      <circle cx={type === "BD" ? 27 : 25} cy="15" r="2" />
    </svg>
  );
}

/** Per-bus wheelchair indicator, optionally decorative when used in a legend. */
export function WheelchairIcon({
  accessible,
  decorative = false,
}: {
  accessible: boolean | undefined;
  decorative?: boolean;
}) {
  if (!accessible) return null;

  return (
    <span
      aria-hidden={decorative || undefined}
      aria-label={decorative ? undefined : "Wheelchair accessible"}
      className="wheelchair-arrival-icon"
      role={decorative ? undefined : "img"}
    >
      ♿
    </span>
  );
}

/** One estimate with its load color, vehicle type, and accessibility status. */
export function BusArrivalChip({ visit }: { visit: BusVisit }) {
  const load = visit.load ?? "unknown";
  const loadLabel = LOAD_LABELS[load];

  return (
    <span
      className={`bus-time-chip load-${load}`}
      title={loadLabel}
    >
      <span>{formatBusArrival(visit.minutes)}</span>
      <BusTypeIcon type={visit.type} />
      <WheelchairIcon accessible={visit.wheelchair} />
      <span className="sr-only">, {loadLabel}</span>
    </span>
  );
}
