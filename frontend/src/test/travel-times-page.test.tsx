import { render, screen, within } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import TravelTimesPage from "../pages/land-transport/TravelTimesPage";

const travelTimeJourneys = vi.hoisted(() => {
  const directionCases = [
    ["AYE", "1", "Eastbound"],
    ["AYE", "2", "Westbound"],
    ["BKE", "1", "Northbound"],
    ["BKE", "2", "Southbound"],
    ["CTE", "1", "Northbound"],
    ["CTE", "2", "Southbound"],
    ["ECP", "1", "Westbound"],
    ["ECP", "2", "Eastbound"],
    ["KJE", "1", "Westbound"],
    ["KJE", "2", "Eastbound"],
    ["PIE", "1", "Westbound"],
    ["PIE", "2", "Eastbound"],
    ["SLE", "1", "Westbound"],
    ["SLE", "2", "Eastbound"],
    ["TPE", "1", "Eastbound"],
    ["TPE", "2", "Westbound"],
  ];

  return directionCases.map(([expressway, direction], index) => ({
    id: `${expressway}-${direction}`,
    expressway,
    direction,
    start: `Start ${index}`,
    end: `End ${index}`,
    minutes: index + 10,
    ...(index === 0 ? { distance_km: 8 } : {}),
  }));
});

vi.mock("../api/queries", () => ({
  useTravelTimes: () => ({
    isPending: false,
    isFetching: false,
    error: null,
    data: {
      data: {
        journeys: travelTimeJourneys,
      },
    },
    refetch: () => undefined,
  }),
}));

describe("expressway travel-time groups", () => {
  it("uses mapped directions and only the requested columns", () => {
    const directionByExpressway: Record<string, Record<string, string>> = {
      AYE: { "1": "Eastbound", "2": "Westbound" },
      BKE: { "1": "Northbound", "2": "Southbound" },
      CTE: { "1": "Northbound", "2": "Southbound" },
      ECP: { "1": "Westbound", "2": "Eastbound" },
      KJE: { "1": "Westbound", "2": "Eastbound" },
      PIE: { "1": "Westbound", "2": "Eastbound" },
      SLE: { "1": "Westbound", "2": "Eastbound" },
      TPE: { "1": "Eastbound", "2": "Westbound" },
    };

    render(
      <MemoryRouter>
        <TravelTimesPage />
      </MemoryRouter>,
    );

    const groups = screen.getAllByRole("region");
    expect(groups).toHaveLength(16);

    for (const [index, journey] of travelTimeJourneys.entries()) {
      const direction = directionByExpressway[journey.expressway][journey.direction];
      const group = screen.getByRole("region", {
        name: `${journey.expressway} · ${direction}`,
      });

      expect(within(group).getByText(direction)).toBeInTheDocument();
      expect(within(group).getByText(`Start ${index} → End ${index}`)).toBeInTheDocument();
      expect(within(group).getByText(`${index + 10} min`)).toBeInTheDocument();
      expect(
        within(group).getAllByRole("columnheader").map((header) => header.textContent),
      ).toEqual(["Direction", "Route", "Estimate"]);
    }

    expect(screen.queryByText("8 km")).not.toBeInTheDocument();
  });
});
