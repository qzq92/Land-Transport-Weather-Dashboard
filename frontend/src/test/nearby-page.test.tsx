import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import NearbyPage from "../pages/NearbyPage";

vi.mock("../api/queries", () => ({
  useNearby: (_latitude: number, _longitude: number, enabled = true) => ({
    isPending: false,
    isFetching: false,
    error: null,
    data: enabled
      ? {
          data: {
            places: [
              {
                id: "park-1",
                name: "Bishan-Ang Mo Kio Park",
                category: "parks",
                distance_m: 350,
                latitude: 1.36,
                longitude: 103.84,
              },
              {
                id: "carpark-1",
                name: "Bishan Community Centre Carpark",
                category: "carparks",
                distance_m: 280,
                latitude: 1.351,
                longitude: 103.851,
              },
              {
                id: "bicycle-parking-1",
                name: "Bishan MRT Bicycle Parking",
                category: "bicycle-parking",
                distance_m: 310,
                latitude: 1.352,
                longitude: 103.852,
              },
              {
                id: "bus-stop-12345",
                name: "Bishan Interchange",
                category: "bus-stops",
                detail: "12345",
                distance_m: 420,
                latitude: 1.35,
                longitude: 103.85,
                address: "Bishan Interchange",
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
                      {
                        minutes: 16,
                        load: "standing",
                        wheelchair: false,
                        type: "SD",
                      },
                    ],
                  },
                ],
              },
              ...Array.from({ length: 5 }, (_, index) => {
                const code = String(12346 + index);
                return {
                  id: `bus-stop-${code}`,
                  name: `Bishan Bus Stop ${code}`,
                  category: "bus-stops",
                  detail: code,
                  distance_m: 500 + index * 50,
                  latitude: 1.35,
                  longitude: 103.85,
                  address: "Bishan Street 12",
                  arrivals: [],
                };
              }),
            ],
          },
        }
      : undefined,
    refetch: () => undefined,
  }),
  usePlaceSearch: (query: string) => ({
    isPending: false,
    isFetching: false,
    error: null,
    data:
      query.trim().length >= 3
        ? {
            data: [
              {
                id: "place-1",
                label: "123456 BISHAN STREET 12",
                latitude: 1.35,
                longitude: 103.85,
              },
            ],
          }
        : { data: [] },
    refetch: () => undefined,
  }),
}));

vi.mock("../components/MapView", () => ({
  MapView: ({
    centre,
    zoom,
    points = [],
  }: {
    centre?: [number, number];
    zoom?: number;
    points?: Array<{ category?: string }>;
  }) => (
    <div
      data-centre={centre?.join(",")}
      data-point-categories={points.map((point) => point.category).join(",")}
      data-testid="nearby-map"
      data-zoom={zoom}
    />
  ),
}));

describe("nearby facilities search", () => {
  it("keeps the search box available before a location is selected", () => {
    render(<NearbyPage />);

    expect(screen.getByLabelText("Address or landmark")).toBeEnabled();
    expect(
      screen.getByPlaceholderText("Postal code or address"),
    ).toBeInTheDocument();
    const searchButton = screen.getByRole("button", { name: "Search" });
    const locationButton = screen.getByRole("button", {
      name: "Use my location",
    });
    expect(searchButton).toBeDisabled();
    expect(searchButton.parentElement).toHaveClass("nearby-search-actions");
    expect(locationButton.parentElement).toBe(searchButton.parentElement);
    expect(screen.getByTestId("nearby-map")).toHaveAttribute(
      "data-centre",
      "1.3521,103.8198",
    );
    expect(
      screen.getByText(
        "Search for a postal address or landmark to show nearby facilities.",
      ),
    ).toBeInTheDocument();
  });

  it("shows address matches and facilities after a search is selected", async () => {
    const user = userEvent.setup();
    render(<NearbyPage />);

    await user.type(
      screen.getByLabelText("Address or landmark"),
      "123456",
    );
    await user.click(screen.getByRole("button", { name: "Search" }));
    await user.click(
      screen.getByRole("option", { name: "123456 BISHAN STREET 12" }),
    );

    expect(screen.getByTestId("nearby-map")).toHaveAttribute(
      "data-centre",
      "1.35,103.85",
    );
    expect(screen.getByTestId("nearby-map")).toHaveAttribute("data-zoom", "16");
    expect(screen.getByText("Bishan-Ang Mo Kio Park")).toBeInTheDocument();
    expect(screen.getByLabelText("Address or landmark")).toHaveValue(
      "123456 BISHAN STREET 12",
    );
    expect(screen.queryByRole("list", { name: "Map legend" })).not.toBeInTheDocument();
    expect(screen.getByTestId("nearby-map")).toHaveAttribute(
      "data-point-categories",
      "search",
    );
    expect(
      screen.queryByText("Enable a facility type to show its locations on the map."),
    ).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Show Parks@SG" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Getting around" }));
    expect(
      screen.queryByRole("button", { name: "Show MRT/LRT" }),
    ).not.toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Show Bus Stops" }));
    const legend = screen.getByRole("list", { name: "Map legend" });
    expect(legend).toHaveTextContent("Bus Stops");
    expect(legend).not.toHaveTextContent("Parks@SG");
    expect(legend).not.toHaveTextContent("Taxi Stands");
    expect(screen.getByRole("button", { name: "Hide Bus Stops" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    const mappedCategories = screen
      .getByTestId("nearby-map")
      .getAttribute("data-point-categories");
    expect(mappedCategories?.split(",").filter((category) => category === "bus-stops"))
      .toHaveLength(6);
    expect(screen.getByText("Bishan Interchange")).toBeInTheDocument();
    expect(screen.getByText("Bus stop 12345")).toBeInTheDocument();
    expect(screen.getByText("420 m")).toBeInTheDocument();
    expect(screen.getByText("Bus stop 12350")).toBeInTheDocument();
    expect(
      screen.getByTitle("Operated by SBS Transit").style.getPropertyValue(
        "--bus-operator-color",
      ),
    ).toBe("#781D7E");
    expect(screen.queryByText("Towards Bedok")).not.toBeInTheDocument();
    expect(screen.queryByText("4 min")).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Park and charge" }));
    expect(screen.getByRole("button", { name: "Show Carparks" })).toHaveAttribute(
      "aria-pressed",
      "false",
    );
    expect(
      screen.getByRole("button", { name: "Show Bicycle Parking" }),
    ).toHaveAttribute("aria-pressed", "false");
    expect(screen.getByTestId("nearby-map")).toHaveAttribute(
      "data-point-categories",
      "search",
    );

    await user.click(screen.getByRole("button", { name: "Show Carparks" }));
    const activeCarparkToggle = screen.getByRole("button", {
      name: "Hide Carparks",
    });
    expect(activeCarparkToggle).toHaveAttribute("aria-pressed", "true");
    expect(
      activeCarparkToggle.querySelector(".nearby-layer-toggle-check")?.textContent,
    ).toBe("✓");
    expect(screen.getByTestId("nearby-map")).toHaveAttribute(
      "data-point-categories",
      "search,carparks",
    );

    await user.click(
      screen.getByRole("button", { name: "Show Bicycle Parking" }),
    );
    expect(
      screen.getByRole("button", { name: "Hide Bicycle Parking" }),
    ).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByTestId("nearby-map")).toHaveAttribute(
      "data-point-categories",
      "search,carparks,bicycle-parking",
    );
  });
});
