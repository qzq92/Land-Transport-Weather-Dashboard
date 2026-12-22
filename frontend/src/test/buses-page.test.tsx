import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import BusesPage from "../pages/land-transport/BusesPage";

vi.mock("../api/queries", () => ({
  useBusLocations: () => ({
    isPending: false,
    isFetching: false,
    error: null,
    data: undefined,
    refetch: vi.fn(),
  }),
  useBusRoute: () => ({
    isPending: false,
    isFetching: false,
    error: null,
    data: undefined,
    refetch: vi.fn(),
  }),
  useBuses: () => ({
    isPending: false,
    isFetching: false,
    error: null,
    data: undefined,
    refetch: vi.fn(),
  }),
}));

vi.mock("../components/MapView", () => ({
  MapView: () => <div aria-label="Bus arrivals map" />,
}));

describe("BusesPage arrival controls", () => {
  it("keeps the service filter without sort radio controls", () => {
    render(
      <MemoryRouter>
        <BusesPage />
      </MemoryRouter>,
    );

    expect(screen.queryAllByRole("radio")).toHaveLength(0);
    expect(
      screen.getByPlaceholderText("Filter service (e.g. 12)"),
    ).toBeInTheDocument();
  });
});
