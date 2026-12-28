import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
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
                  direction: "N",
                  speed: { low: 15, high: 25 },
                },
              },
              periods: [
                {
                  timePeriod: { text: "Evening" },
                  regions: {
                    north: { text: "Cloudy" },
                    east: { text: "Light Rain" },
                    south: { text: "Cloudy" },
                    west: { text: "Cloudy" },
                    central: { text: "Light Rain" },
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

afterEach(() => vi.unstubAllGlobals());

describe("weather forecast page", () => {
  it("displays the tabs in order and loads one aggregate response for all three", async () => {
    const user = userEvent.setup();
    const fetchMock = renderForecasts(forecastData);

    const tabList = await screen.findByRole("tablist", { name: "Forecast time range" });
    expect(within(tabList).getAllByRole("tab").map((tab) => tab.textContent))
      .toEqual(["Next 2 hours", "Next 24 hours", "Next 4 days"]);

    expect(screen.getByRole("tab", { selected: true })).toHaveTextContent("Next 2 hours");
    const twoHour = within(screen.getByRole("tabpanel", { name: "Next 2 hours" }));
    expect(twoHour.getByText("Bedok")).toBeVisible();
    expect(twoHour.getByText("Light Rain")).toBeVisible();
    expect(screen.queryByText("24–33 °C")).not.toBeInTheDocument();

    await user.click(screen.getByRole("tab", { name: "Next 24 hours" }));
    const twentyFourHour = within(screen.getByRole("tabpanel", { name: "Next 24 hours" }));
    expect(twentyFourHour.getByText("24–33 °C")).toBeVisible();
    const evening = twentyFourHour.getByRole("heading", { name: "Evening" }).closest("article")!;
    expect(within(evening).getAllByRole("listitem").map((item) => item.querySelector("span")?.textContent))
      .toEqual(["North", "East", "South", "West", "Central"]);
    expect(twentyFourHour.getAllByText("North")).toHaveLength(2);
    expect(screen.queryByText("Bedok")).not.toBeInTheDocument();

    await user.click(screen.getByRole("tab", { name: "Next 4 days" }));
    const fourDay = within(screen.getByRole("tabpanel", { name: "Next 4 days" }));
    expect(screen.getAllByRole("tabpanel")).toHaveLength(1);
    expect(fourDay.getAllByRole("heading", { level: 3 }).map((node) => node.textContent))
      .toEqual(["Tuesday", "Wednesday", "Thursday", "Friday"]);
    expect(fourDay.getAllByText("Afternoon thundery showers")).toHaveLength(4);
    expect(screen.queryByRole("heading", { name: "Evening" })).not.toBeInTheDocument();
    expect(fetchMock).toHaveBeenCalledTimes(1);
    const [url, options] = fetchMock.mock.calls[0];
    expect(new URL(url, window.location.origin).pathname).toBe("/api/v1/weather/forecasts");
    expect(options?.method ?? "GET").toBe("GET");
  });

  it("moves focus and selection with arrows, Home, and End", async () => {
    const user = userEvent.setup();
    renderForecasts(forecastData);
    const first = await screen.findByRole("tab", { name: "Next 2 hours" });
    const last = screen.getByRole("tab", { name: "Next 4 days" });

    await user.tab();
    expect(first).toHaveFocus();
    await user.keyboard("{ArrowLeft}");
    expect(last).toHaveFocus();
    expect(last).toHaveAttribute("aria-selected", "true");
    await user.keyboard("{Home}{ArrowRight}");
    expect(screen.getByRole("tab", { name: "Next 24 hours", selected: true })).toHaveFocus();
    await user.keyboard("{End}");
    expect(last).toHaveFocus();
    await user.tab();
    expect(screen.getByRole("tabpanel", { name: "Next 4 days" })).toHaveFocus();
  });

  it("shows available forecast feeds when another provider fails", async () => {
    const user = userEvent.setup();
    renderForecasts({
      data: {
        "2-hour": forecastData.data["2-hour"],
        "4-day": forecastData.data["4-day"],
      },
      errors: { "24-hour": "provider unavailable" },
      generated_at: forecastData.generated_at,
    });

    expect(await screen.findByText("Bedok")).toBeVisible();
    expect(screen.queryByText("This forecast source is temporarily unavailable.")).not.toBeInTheDocument();
    await user.click(screen.getByRole("tab", { name: "Next 24 hours" }));
    const twentyFourHour = within(screen.getByRole("tabpanel", { name: "Next 24 hours" }));
    expect(
      twentyFourHour.getByText("This forecast source is temporarily unavailable."),
    ).toBeVisible();
    await user.click(screen.getByRole("tab", { name: "Next 4 days" }));
    expect(screen.getByRole("heading", { name: "Friday" })).toBeVisible();
  });
});
