import { fireEvent, render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import TransportPage from "../pages/land-transport/TransportPage";

vi.mock("../api/queries", () => ({
  useTransport: () => ({
    isPending: false,
    isFetching: false,
    error: null,
    data: {
      data: {
        metrics: [{ id: "taxis", label: "Taxis", value: 12 }],
        points: [
          {
            id: "speed-camera-0",
            name: "Ayer Rajah Expressway towards City",
            latitude: 1.298237,
            longitude: 103.781679,
            category: "speed-camera",
            detail: "Fixed Speed Camera",
          },
          {
            id: "faulty-light-1",
            name: "Traffic light TL-001",
            latitude: 1.3666667,
            longitude: 103.8333333,
            category: "faulty-light-blackout",
            detail: "Blackout (technical alarm type 2)",
          },
          {
            id: "faulty-light-2",
            name: "Traffic light TL-002",
            latitude: 1.3756,
            longitude: 103.8423,
            category: "faulty-light-flashing-yellow",
            detail: "Flashing yellow (technical alarm type 13)",
          },
        ],
        incidents: [
          {
            id: "road-1",
            title: "PIE slow traffic",
            severity: "warning",
          },
        ],
        train_status: [
          {
            id: "rail-1",
            title: "NEL delay",
            detail: "Additional travel time towards HarbourFront.",
            severity: "warning",
          },
        ],
      },
    },
    refetch: () => undefined,
  }),
}));

vi.mock("../components/MapView", () => ({
  MapView: ({ points }: { points: { id: string; name: string }[] }) => (
    <div data-testid="transport-map">
      {points.map((point) => (
        <span key={point.id}>{point.name}</span>
      ))}
    </div>
  ),
}));

describe("transport page layout", () => {
  it("places rail advisories to the right of the map", () => {
    render(
      <MemoryRouter>
        <TransportPage />
      </MemoryRouter>,
    );

    const railHeading = screen.getByRole("heading", { name: "Rail advisories" });
    const mapHeading = screen.getByRole("heading", { name: "Road network map" });
    const roadHeading = screen.getByRole("heading", { name: "Road advisories" });

    expect(railHeading.closest(".transport-right-rail")).toBeTruthy();
    expect(mapHeading.closest(".transport-map-card")).toBeTruthy();
    expect(roadHeading.closest(".transport-operations-rail")).toBeTruthy();
    expect(screen.getByText("NEL delay")).toBeInTheDocument();
    expect(screen.getByText("PIE slow traffic")).toBeInTheDocument();
    const roadAdvisoryList = screen.getByRole("region", {
      name: "Road advisories list",
    });
    expect(roadAdvisoryList).toHaveClass("road-advisories-scroll");
    expect(roadAdvisoryList).toHaveAttribute("tabindex", "0");
    expect(
      screen.getByRole("button", {
        name: "Bridges / Underpasses / Flyovers",
      }),
    ).toHaveAttribute("aria-pressed", "false");
    const speedCameraLayer = screen.getByRole("button", {
      name: "Speed cameras",
    });
    expect(speedCameraLayer).toHaveAttribute("aria-pressed", "false");
    expect(
      screen.queryByText("Ayer Rajah Expressway towards City"),
    ).not.toBeInTheDocument();

    const faultyLightsLayer = screen.getByRole("button", {
      name: "Faulty traffic lights",
    });
    expect(faultyLightsLayer).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByText("Traffic light TL-001")).toBeInTheDocument();
    expect(screen.getByText("Traffic light TL-002")).toBeInTheDocument();
    fireEvent.click(faultyLightsLayer);
    expect(faultyLightsLayer).toHaveAttribute("aria-pressed", "false");
    expect(screen.queryByText("Traffic light TL-001")).not.toBeInTheDocument();

    fireEvent.click(speedCameraLayer);

    expect(speedCameraLayer).toHaveAttribute("aria-pressed", "true");
    expect(
      screen.getByText("Ayer Rajah Expressway towards City"),
    ).toBeInTheDocument();
  });
});
