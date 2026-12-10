import { NavLink } from "react-router-dom";
import { useTravelTimes } from "../api/queries";
import { DataPanel } from "../components/DataPanel";
import { PageHeader } from "../components/PageElements";
import { EmptyState, QueryState } from "../components/QueryState";

const expresswayDirections: Record<string, Record<string, string>> = {
  AYE: { "1": "Eastbound", "2": "Westbound" },
  BKE: { "1": "Northbound", "2": "Southbound" },
  CTE: { "1": "Northbound", "2": "Southbound" },
  ECP: { "1": "Westbound", "2": "Eastbound" },
  KJE: { "1": "Westbound", "2": "Eastbound" },
  PIE: { "1": "Westbound", "2": "Eastbound" },
  SLE: { "1": "Westbound", "2": "Eastbound" },
  TPE: { "1": "Eastbound", "2": "Westbound" },
};

const expresswayOrder = Object.keys(expresswayDirections);

function getExpresswayName(name: string) {
  const normalized = name.trim().toUpperCase();
  return expresswayOrder.find((expressway) =>
    normalized.startsWith(expressway),
  ) ?? normalized;
}

function getDirectionName(expressway: string, direction: string) {
  return expresswayDirections[expressway]?.[direction.trim()] ??
    `Direction ${direction.trim() || "unknown"}`;
}

/** Expressway journey-time estimates from LTA travel-time feeds. */
export default function TravelTimesPage() {
  const query = useTravelTimes();
  const journeys = query.data?.data.journeys ?? [];
  const journeyGroups = journeys.reduce<
    Map<string, { expressway: string; direction: string; journeys: typeof journeys }>
  >((groups, journey) => {
    const expressway = getExpresswayName(journey.expressway);
    const direction = getDirectionName(expressway, journey.direction);
    const key = `${expressway}:${direction}`;
    const group = groups.get(key);

    if (group) {
      group.journeys.push(journey);
    } else {
      groups.set(key, { expressway, direction, journeys: [journey] });
    }

    return groups;
  }, new Map());
  const sortedJourneyGroups = [...journeyGroups.values()].sort((first, second) => {
    const firstOrder = expresswayOrder.indexOf(first.expressway);
    const secondOrder = expresswayOrder.indexOf(second.expressway);
    const normalizedFirstOrder = firstOrder === -1 ? expresswayOrder.length : firstOrder;
    const normalizedSecondOrder = secondOrder === -1 ? expresswayOrder.length : secondOrder;

    return normalizedFirstOrder - normalizedSecondOrder ||
      first.direction.localeCompare(second.direction);
  });

  return (
    <>
      <PageHeader
        title="Estimated travel times"
        description="Current point-to-point journey estimates grouped by expressway and direction."
      />
      <div className="subnav" aria-label="Transport views">
        <NavLink to="/transport" end>Network</NavLink>
        <NavLink to="/transport/travel-times">Travel times</NavLink>
        <NavLink to="/transport/cameras">Cameras</NavLink>
      </div>
      <QueryState
        loading={query.isPending}
        error={query.error}
        fetching={query.isFetching}
        meta={query.data?.meta}
        onRetry={() => void query.refetch()}
      >
        <DataPanel
          title="Expressway journeys"
          eyebrow={`${journeys.length} live estimates`}
        >
          {sortedJourneyGroups.length ? (
            <div className="travel-time-groups">
              {sortedJourneyGroups.map((group) => (
                <section
                  className="travel-time-group"
                  key={`${group.expressway}:${group.direction}`}
                  aria-labelledby={`travel-time-${group.expressway}-${group.direction}`}
                >
                  <h3 id={`travel-time-${group.expressway}-${group.direction}`}>
                    {group.expressway} · {group.direction}
                  </h3>
                  <div className="table-scroll">
                    <table>
                      <caption className="sr-only">
                        {group.expressway} {group.direction} estimated travel times
                      </caption>
                      <thead>
                        <tr>
                          <th scope="col">Direction</th>
                          <th scope="col">Route</th>
                          <th scope="col">Estimate</th>
                        </tr>
                      </thead>
                      <tbody>
                        {group.journeys.map((journey) => (
                          <tr key={journey.id}>
                            <td>{group.direction}</td>
                            <td>{journey.start} → {journey.end}</td>
                            <td>
                              <span className="time-pill">{journey.minutes} min</span>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </section>
              ))}
            </div>
          ) : (
            <EmptyState>No travel-time estimates are available.</EmptyState>
          )}
        </DataPanel>
      </QueryState>
    </>
  );
}
