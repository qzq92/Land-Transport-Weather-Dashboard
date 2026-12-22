import type {
  BusRouteDirection,
  BusRouteStop,
  BusVisit,
} from "../../api/schema";
import { BusArrivalChip } from "../../components/BusArrivalIndicators";
import { getBusOperatorConfig } from "../../config/busOperators";

/** Provides a neutral fallback for route data without live visit details. */
function routeStopArrival(stop: BusRouteStop): BusVisit {
  return stop.next_arrival ?? {
    minutes: stop.next_arrival_minutes ?? null,
    load: "unknown",
  };
}

/** One independently scrollable bus-route direction and its operating details. */
export function BusRouteDirectionCard({
  direction,
  serviceNo,
}: {
  direction: BusRouteDirection;
  serviceNo: string;
}) {
  const operator = getBusOperatorConfig(direction.operator);

  return (
    <article className="bus-route-card">
      <header className="bus-route-card-header">
        <div>
          <h2>
            Service {serviceNo} · Direction {direction.direction}
          </h2>
          <p>
            {direction.origin} to {direction.destination}
            {direction.first_bus && direction.last_bus
              ? ` · Weekday ${direction.first_bus}–${direction.last_bus}`
              : ""}
          </p>
        </div>
        <div
          aria-label={`Operator: ${operator.name}`}
          className="bus-route-operator"
          role="group"
        >
          <span>Operator</span>
          <strong>{operator.name}</strong>
        </div>
      </header>
      <div className="bus-route-table-wrap">
        <table className="bus-route-table">
          <thead>
            <tr>
              <th scope="col">Bus Stop Description (Code)</th>
              <th scope="col">Next Bus Arrival</th>
            </tr>
          </thead>
          <tbody>
            {direction.stops.map((stop, index) => (
              <tr key={`${direction.direction}-${stop.sequence}-${stop.code}`}>
                <th scope="row">
                  <span
                    className={`bus-route-stop-number is-direction-${direction.direction}`}
                  >
                    {index + 1}
                  </span>
                  {stop.name} ({stop.code})
                </th>
                <td>
                  <span className="bus-time-chips">
                    <BusArrivalChip visit={routeStopArrival(stop)} />
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </article>
  );
}
