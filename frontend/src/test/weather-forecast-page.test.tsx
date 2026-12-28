import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import WeatherForecastPage from "../pages/WeatherForecastPage";

const queryMocks = vi.hoisted(() => ({
  query: vi.fn(),
}));

vi.mock("../api/queries", () => ({
  useWeatherForecasts: () => queryMocks.query(),
}));

const forecastData = {
  data: {
    "2-hour": {
      data: {
        items: [
          {
            valid_period: {
              start: "2026-12-28T19:00:00+08:00",
              end: "2026-12-28T21:00:00+08:00",
            },
            forecasts: [
              { area: "Bedok", forecast: "Light Rain" },
              { area: "Tuas", forecast: "Cloudy" },
            ],
          },
        ],
      },
      meta: { fetched_at: "2026-12-28T11:00:00Z" },
    },
    "24-hour": {
      data: {
        data: {
          records: [
            {
              general: {
                validPeriod: { text: "6 PM to 6 PM" },
                forecast: { text: "Thundery Showers" },
                temperature: { low: 24, high: 33 },
                relativeHumidity: { low: 60, high: 95 },
                wind: {
                  direction: "NNE",
                  speed: { low: 15, high: 25 },
                },
              },
              periods: [
                {
                  timePeriod: { text: "Evening" },
                  regions: {
                    east: { text: "Light Rain" },
                    west: { text: "Cloudy" },
                  },
                },
              ],
            },
          ],
        },
      },
      meta: { fetched_at: "2026-12-28T11:00:00Z" },
    },
    "4-day": {
      data: {
        data: {
          records: [
            {
              forecasts: [
                {
                  day: "Tuesday",
                  timestamp: "2026-12-29T00:00:00+08:00",
                  forecast: {
                    text: "Thundery Showers",
                    summary: "Afternoon thundery showers",
                  },
                  temperature: { low: 24, high: 33 },
                  relativeHumidity: { low: 60, high: 95 },
                  wind: {
                    direction: "NNE",
                    speed: { low: 15, high: 25 },
                  },
                },
              ],
            },
          ],
        },
      },
      meta: { fetched_at: "2026-12-28T11:00:00Z" },
    },
  },
  errors: {},
  generated_at: "2026-12-28T11:00:00Z",
};

describe("weather forecast page", () => {
  it("shows all horizons and renders each provider's forecast data", () => {
    queryMocks.query.mockReturnValue({
      isPending: false,
      isFetching: false,
      error: null,
      data: forecastData,
      refetch: vi.fn(),
    });

    render(<WeatherForecastPage />);

    expect(screen.getByRole("heading", { name: "Weather Forecast" })).toBeInTheDocument();
    expect(screen.getByText("Bedok")).toBeInTheDocument();
    expect(screen.getAllByText("Light Rain")).toHaveLength(2);
    expect(screen.getAllByText("24–33 °C")).toHaveLength(2);
    expect(screen.getByText("Evening")).toBeInTheDocument();
    expect(screen.getByText("Tuesday")).toBeInTheDocument();
    expect(screen.getByText("Afternoon thundery showers")).toBeInTheDocument();
  });

  it("shows available forecast feeds when another provider fails", () => {
    queryMocks.query.mockReturnValue({
      isPending: false,
      isFetching: false,
      error: null,
      data: {
        data: { "2-hour": forecastData.data["2-hour"] },
        errors: { "24-hour": "provider unavailable", "4-day": "provider unavailable" },
        generated_at: forecastData.generated_at,
      },
      refetch: vi.fn(),
    });

    render(<WeatherForecastPage />);

    expect(screen.getByRole("status")).toHaveTextContent(
      "Some forecast sources are temporarily unavailable.",
    );
    expect(screen.getByText("Bedok")).toBeInTheDocument();
    expect(
      screen.getAllByText("This forecast source is temporarily unavailable."),
    ).toHaveLength(2);
  });
});
