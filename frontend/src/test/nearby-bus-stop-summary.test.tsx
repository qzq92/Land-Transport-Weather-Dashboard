import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { NearbyPlace } from "../api/schema";
import { NearbyBusStopSummary } from "../components/NearbyBusStopSummary";

const BUS_STOP: NearbyPlace = {
  id: "bus-stop-53009",
  name: "Bishan Interchange",
  category: "bus-stops",
  detail: "53009",
  address: "Bishan Road",
  distance_m: 420,
  latitude: 1.35,
  longitude: 103.85,
  arrivals: [
    {
      service_no: "52",
      operator: "SBST",
      destination: "Bedok",
      visits: [
        {
          minutes: 4,
          load: "seats",
          wheelchair: true,
          type: "DD",
        },
      ],
    },
  ],
};

describe("nearby bus-stop summary", () => {
  it("keeps list details in one horizontally scrollable row", () => {
    render(
      <NearbyBusStopSummary
        place={BUS_STOP}
        distanceLabel="420 m"
      />,
    );

    const summary = screen.getByRole("group", {
      name: "Bus stop details for Bishan Interchange",
    });
    expect(summary).toHaveClass("is-list");
    expect(summary).toHaveAttribute("tabindex", "0");
    expect(screen.getByText("Bus stop 53009")).toBeInTheDocument();
    expect(screen.getByText("Bishan Road")).toBeInTheDocument();
    expect(screen.getByText("420 m")).toBeInTheDocument();
    expect(screen.getByTitle("Operated by SBS Transit")).toHaveTextContent("52");
  });

  it("shows identifier, name, location, and service number without arrival details", () => {
    const { container } = render(
      <NearbyBusStopSummary
        place={BUS_STOP}
        distanceLabel="420 m"
        variant="popup"
      />,
    );

    expect(container.querySelector(".nearby-bus-stop-summary")).toHaveClass(
      "is-popup",
    );
    expect(screen.getByText("Bishan Interchange")).toBeInTheDocument();
    expect(screen.getByText("Bus stop 53009")).toBeInTheDocument();
    expect(screen.getByText("Bishan Road")).toBeInTheDocument();
    expect(screen.getByText("420 m")).toBeInTheDocument();
    expect(screen.getByTitle("Operated by SBS Transit")).toHaveTextContent("52");
    expect(screen.queryByText("Towards Bedok")).not.toBeInTheDocument();
    expect(screen.queryByText("4 min")).not.toBeInTheDocument();
  });

  it("shows an empty service state when no services are reported", () => {
    render(
      <NearbyBusStopSummary
        place={{ ...BUS_STOP, arrivals: [] }}
        distanceLabel="420 m"
      />,
    );

    expect(screen.getByText("No services reported")).toBeInTheDocument();
  });
});
