import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import type { ApiEnvelope, WeatherForecasts } from "../api/schema";
import WeatherForecastPage from "../pages/WeatherForecastPage";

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
              forecasts: ["Tuesday", "Wednesday", "Thursday", "Friday"].map(
                (day) => ({
                  day,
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
                }),
              ),
            },
          ],
        },
      },
      meta: { fetched_at: "2026-12-28T11:00:00Z" },
    },
  },
  errors: {},
  generated_at: "2026-12-28T11:00:00Z",
} satisfies ApiEnvelope<WeatherForecasts>;

/** Renders the real query and API client against a mocked HTTP response. */
function renderForecasts(bundle: ApiEnvelope<WeatherForecasts>) {
  const fetchMock = vi.fn<(input: string, init?: RequestInit) => Promise<Response>>()
    .mockResolvedValueOnce(Response.json(bundle));
  vi.stubGlobal("fetch", fetchMock);
  render(
    <QueryClientProvider client={new QueryClient()}>
      <WeatherForecastPage />
    </QueryClientProvider>,
  );
  return fetchMock;
}

/** Finds a forecast panel by its visible heading and scopes assertions to it. */
async function forecastPanel(heading: string) {
  const panel = (await screen.findByRole("heading", { name: heading })).closest("section");
  if (!panel) throw new Error(`Forecast panel missing: ${heading}`);
  return within(panel);
}

afterEach(() => vi.unstubAllGlobals());

describe("weather forecast page", () => {
  it("requests the aggregate route once and displays all three horizons", async () => {
    const fetchMock = renderForecasts(forecastData);

    const twoHour = await forecastPanel("Next 2 hours");
    const twentyFourHour = await forecastPanel("Next 24 hours");
    const fourDay = await forecastPanel("Next 4 days");

    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, options] = fetchMock.mock.calls[0];
    expect(new URL(url, window.location.origin).pathname).toBe("/api/v1/weather/forecasts");
    expect(options?.method ?? "GET").toBe("GET");
    expect(twoHour.getByText("Bedok")).toBeVisible();
    expect(twoHour.getByText("Light Rain")).toBeVisible();
    expect(twentyFourHour.getByText("24–33 °C")).toBeVisible();
    expect(twentyFourHour.getByRole("heading", { name: "Evening" })).toBeVisible();
    expect(twentyFourHour.getByText("east")).toBeVisible();
    expect(fourDay.getAllByRole("heading", { level: 3 }).map((node) => node.textContent))
      .toEqual(["Tuesday", "Wednesday", "Thursday", "Friday"]);
    expect(fourDay.getAllByText("Afternoon thundery showers")).toHaveLength(4);
  });

  it("shows available forecast feeds when another provider fails", async () => {
    renderForecasts({
      data: {
        "2-hour": forecastData.data["2-hour"],
        "4-day": forecastData.data["4-day"],
      },
      errors: { "24-hour": "provider unavailable" },
      generated_at: forecastData.generated_at,
    });

    const twentyFourHour = await forecastPanel("Next 24 hours");

    expect(screen.getByRole("status")).toHaveTextContent(
      "Some forecast sources are temporarily unavailable.",
    );
    expect(screen.getByText("Bedok")).toBeVisible();
    expect(screen.getByRole("heading", { name: "Friday" })).toBeVisible();
    expect(
      twentyFourHour.getByText("This forecast source is temporarily unavailable."),
    ).toBeVisible();
  });
});
