import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { MemoryRouter, useLocation } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import { AppRoutes } from "../App";

vi.mock("../api/queries", () => ({
  useRailStatus: () => ({
    isPending: false,
    data: {
      data: {
        state: "normal",
        summary: "All train services are operational",
        updated_at: "2026-10-30T12:00:00+08:00",
      },
    },
  }),
}));

vi.mock("../pages/HomePage", () => ({
  default: () => <h1>Overview route</h1>,
}));
vi.mock("../pages/DataGovVisualisePage", () => ({
  default: () => <h1>Data visualisation route</h1>,
}));
vi.mock("../pages/WeatherPage", () => ({
  default: () => <h1>Weather route</h1>,
}));
vi.mock("../pages/WeatherForecastPage", () => ({
  default: () => <h1>Weather forecast route</h1>,
}));
vi.mock("../pages/EnvironmentPage", () => ({
  default: () => <h1>Environment route</h1>,
}));
vi.mock("../pages/HealthcarePage", () => ({
  default: () => <h1>Healthcare route</h1>,
}));
vi.mock("../pages/land-transport/TransportPage", () => ({
  default: () => <h1>Transport route</h1>,
}));
vi.mock("../pages/land-transport/TravelTimesPage", () => ({
  default: () => <h1>Travel times route</h1>,
}));
vi.mock("../pages/land-transport/CamerasPage", () => ({
  default: () => <h1>Cameras route</h1>,
}));
vi.mock("../pages/land-transport/CrowdingPage", () => ({
  default: ({ isForecast }: { isForecast?: boolean }) => (
    <h1>{isForecast ? "Crowd forecast route" : "Crowding route"}</h1>
  ),
}));
vi.mock("../pages/land-transport/BusesPage", () => ({
  default: () => <h1>Buses route</h1>,
}));
vi.mock("../pages/NearbyPage", () => ({
  default: () => <h1>Nearby route</h1>,
}));

const landTransportViews = [
  ["/transport", "/land-transport/road", "Transport route", "Road network"],
  [
    "/transport/travel-times", "/land-transport/road/travel-times",
    "Travel times route", "Travel times",
  ],
  ["/transport/cameras", "/land-transport/road/cameras", "Cameras route", "Cameras"],
  ["/transit/crowding", "/land-transport/transit/crowding", "Crowding route", "Station crowding"],
  [
    "/transit/crowding/forecast", "/land-transport/transit/crowding/forecast",
    "Crowd forecast route", "Station crowd forecast",
  ],
  ["/transit/buses", "/land-transport/transit/buses", "Buses route", "Bus arrivals & services"],
] as const;

/** Makes the resulting location visible after a router redirect. */
function CurrentLocation() {
  const { pathname, search, hash } = useLocation();
  return <output aria-label="Current URL">{pathname}{search}{hash}</output>;
}

describe("application routing", () => {
  it.each([
    ["/", "Overview route"],
    ["/datasets/visualise", "Data visualisation route"],
    ["/weather/realtime", "Weather route"],
    ["/weather/forecast", "Weather forecast route"],
    ["/environment", "Environment route"],
    ["/healthcare", "Healthcare route"],
    ["/nearby", "Nearby route"],
  ])("renders %s", async (path, heading) => {
    render(
      <MemoryRouter initialEntries={[path]}>
        <AppRoutes />
      </MemoryRouter>,
    );

    expect(
      await screen.findByRole("heading", { name: heading }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("region", { name: "Rail service status" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("link", { name: "Ask and Visualise Data.Gov datasets" }),
    ).toHaveAttribute("href", "/datasets/visualise");
    expect(
      screen.getByRole("link", { name: "Weather Forecast" }),
    ).toHaveAttribute("href", "/weather/forecast");
  });

  it.each(landTransportViews)(
    "renders the Land Transport tab for %s deep links",
    async (_legacy, path, heading, label) => {
      render(
        <MemoryRouter initialEntries={[path]}>
          <AppRoutes />
        </MemoryRouter>,
      );

      expect(await screen.findByRole("heading", { name: heading })).toBeInTheDocument();
      const primary = within(screen.getByRole("navigation", { name: "Dashboard sections" }));
      expect(primary.getByRole("link", { name: "Land Transport", current: "page" }))
        .toHaveAttribute("href", "/land-transport");
      expect(primary.queryByRole("link", { name: "Transit" })).not.toBeInTheDocument();
      expect(primary.queryByRole("link", { name: "Road & Transport" })).not.toBeInTheDocument();

      const tabs = within(screen.getByRole("navigation", { name: "Land Transport views" }));
      expect(tabs.getAllByRole("link")).toHaveLength(landTransportViews.length);
      expect(tabs.getAllByRole("link", { current: "page" })).toEqual([
        tabs.getByRole("link", { name: label }),
      ]);
      expect(tabs.getByRole("link", { name: label })).toHaveAttribute("href", path);
    },
  );

  it.each(landTransportViews)(
    "redirects %s bookmarks without losing search parameters or fragments",
    async (legacyPath, path, heading) => {
      const suffix = "?ref=bookmark#view";
      render(
        <MemoryRouter initialEntries={[`${legacyPath}${suffix}`]}>
          <CurrentLocation />
          <AppRoutes />
        </MemoryRouter>,
      );

      expect(await screen.findByRole("heading", { name: heading })).toBeInTheDocument();
      expect(screen.getByLabelText("Current URL")).toHaveTextContent(`${path}${suffix}`);
    },
  );

  it("opens the road network from the section entry, then navigates to a transit tab", async () => {
    const user = userEvent.setup();
    render(
      <MemoryRouter initialEntries={["/land-transport"]}>
        <CurrentLocation />
        <AppRoutes />
      </MemoryRouter>,
    );

    expect(await screen.findByRole("heading", { name: "Transport route" })).toBeInTheDocument();
    expect(screen.getByLabelText("Current URL")).toHaveTextContent("/land-transport/road");
    await user.click(screen.getByRole("link", { name: "Bus arrivals & services" }));
    expect(await screen.findByRole("heading", { name: "Buses route" })).toBeInTheDocument();
    expect(screen.getByLabelText("Current URL")).toHaveTextContent("/land-transport/transit/buses");
  });

  it("keeps the all-lines dropdown beside the live-data indicator", async () => {
    render(
      <MemoryRouter initialEntries={["/"]}>
        <AppRoutes />
      </MemoryRouter>,
    );

    const railStatus = await screen.findByRole("region", {
      name: "Rail service status",
    });

    expect(railStatus.parentElement).toHaveClass("topbar-status-group");
    expect(screen.getByText("View all lines")).toBeInTheDocument();
    expect(railStatus.querySelectorAll("details li")).toHaveLength(9);
  });

  it("renders a not-found view for unknown paths", async () => {
    render(
      <MemoryRouter initialEntries={["/not-a-route"]}>
        <AppRoutes />
      </MemoryRouter>,
    );

    expect(
      await screen.findByRole("heading", { name: "Page not found" }),
    ).toBeInTheDocument();
  });
});
