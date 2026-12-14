import type { BusRouteDirection } from "../api/schema";
import { getBusOperatorConfig } from "../config/busOperators";
import { formatBusArrival } from "../utils/busArrival";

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
            {direction.stops.map((stop) => (
              <tr key={`${direction.direction}-${stop.sequence}-${stop.code}`}>
                <th scope="row">
                  {stop.name} ({stop.code})
                </th>
                <td>
                  <span className="bus-time-chips">
                    <span
                      className={
                        stop.next_arrival_minutes !== undefined
                        && stop.next_arrival_minutes !== null
                        && stop.next_arrival_minutes <= 0
                          ? "is-next"
                          : undefined
                      }
                    >
                      {formatBusArrival(stop.next_arrival_minutes)}
                    </span>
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
