import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import WeatherPage from "../pages/WeatherPage";

const queryMocks = vi.hoisted(() => ({
  radarEnabled: vi.fn(),
  mapView: vi.fn(),
}));

vi.mock("../api/queries", () => ({
  useWeather: () => ({
    isPending: false,
    isFetching: false,
    error: null,
    data: { data: { metrics: [], readings: [], alerts: [] } },
    refetch: vi.fn(),
  }),
  useWeatherRadar: (enabled: boolean) => {
    queryMocks.radarEnabled(enabled);
    return {
      isPending: false,
      isFetching: false,
      error: null,
      data: {
        data: {
          image_url: "https://images.example/radar.png",
          timestamp: "2026-11-26T22:15:00+08:00",
          updated_at: "2026-11-26T22:14:13+08:00",
          expires_at: "2026-11-26T22:37:50+08:00",
          range: "70km",
          format: "png",
          projection: "Azimuthal Equidistant",
          centre: { longitude: 103.97, latitude: 1.35 },
          boundary: {
            upper_left: { longitude: 103.34, latitude: 1.98 },
            lower_right: { longitude: 104.6, latitude: 0.72 },
            crs: "EPSG:4326",
          },
        },
      },
      refetch: vi.fn(),
    };
  },
}));

vi.mock("../components/MapView", () => ({
  MapView: (props: { ariaLabel: string }) => {
    queryMocks.mapView(props);
    return <div role="region" aria-label={props.ariaLabel} />;
  },
}));

describe("weather radar view", () => {
  it("loads and displays the 70 km radar only after it is selected", async () => {
    const user = userEvent.setup();
    render(<WeatherPage />);

    expect(queryMocks.radarEnabled).toHaveBeenLastCalledWith(false);
    expect(
      screen.getByRole("region", { name: "Singapore weather sensor map" }),
    ).toBeInTheDocument();

    await user.click(
      screen.getByRole("button", { name: "Weather radar (70 km)" }),
    );

    expect(queryMocks.radarEnabled).toHaveBeenLastCalledWith(true);
    expect(
      screen.getByRole("region", {
        name: "Singapore 70 kilometre weather radar",
      }),
    ).toBeInTheDocument();
    expect(screen.getByText(/rainfall echoes/i)).toBeInTheDocument();

    const radarMap = queryMocks.mapView.mock.calls
      .map(([props]) => props)
      .find(
        (props) => props.ariaLabel === "Singapore 70 kilometre weather radar",
      );
    expect(radarMap).toMatchObject({
      centre: [1.35, 103.97],
      zoom: 13,
      maxBounds: [
        [0.72, 103.34],
        [1.98, 104.6],
      ],
    });
  });
});
