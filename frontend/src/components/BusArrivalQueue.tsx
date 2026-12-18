import type { BusArrival } from "../api/schema";
import { formatBusArrival } from "../utils/busArrival";
import { BusServiceNumber } from "./BusServiceNumber";

function soonestArrival(arrival: BusArrival): number | null {
  const estimates = arrival.visits
    .map((visit) => visit.minutes)
    .filter((minutes): minutes is number => minutes !== null);
  return estimates.length ? Math.min(...estimates) : null;
}

/** Shows bus services as a left-to-right queue ordered by their next arrival. */
export function BusArrivalQueue({ arrivals }: { arrivals: BusArrival[] }) {
  const orderedArrivals = [...arrivals].sort((left, right) => {
    const leftMinutes = soonestArrival(left) ?? Number.POSITIVE_INFINITY;
    const rightMinutes = soonestArrival(right) ?? Number.POSITIVE_INFINITY;
    return (
      leftMinutes - rightMinutes ||
      left.service_no.localeCompare(right.service_no, undefined, {
        numeric: true,
      })
    );
  });

  if (!orderedArrivals.length) return null;

  return (
    <section aria-label="Arrival queue" className="bus-arrival-queue-section">
      <h3>Arriving soonest</h3>
      <ol
        aria-label="Bus services ordered by next arrival"
        className="bus-arrival-queue"
      >
        {orderedArrivals.map((arrival) => (
          <li key={arrival.service_no}>
            <div className="bus-arrival-queue-entry">
              <BusServiceNumber
                arrow
                operator={arrival.operator}
                serviceNo={arrival.service_no}
              />
              <span>{formatBusArrival(soonestArrival(arrival))}</span>
            </div>
          </li>
        ))}
      </ol>
    </section>
  );
}
