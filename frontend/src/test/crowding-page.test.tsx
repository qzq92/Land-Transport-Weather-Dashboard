import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import CrowdingPage from "../pages/land-transport/CrowdingPage";

const realtimeReadings = [
  {
    id: "cc1",
    station: "CC1",
    station_name: "Dhoby Ghaut",
    line: "CCL",
    level: "low",
    start_time: "2026-09-12T08:00:00+08:00",
    end_time: "2026-09-12T08:10:00+08:00",
  },
  {
    id: "cc2",
    station: "CC2",
    station_name: "Bras Basah",
    line: "CCL",
    level: "high",
    start_time: "2026-09-12T08:00:00+08:00",
    end_time: "2026-09-12T08:10:00+08:00",
  },
];

const forecastReadings = [
  ...realtimeReadings,
  {
    id: "cc1-later",
    station: "CC1",
    station_name: "Dhoby Ghaut",
    line: "CCL",
    level: "moderate",
    start_time: "2026-09-12T08:10:00+08:00",
    end_time: "2026-09-12T08:20:00+08:00",
  },
];

vi.mock("../api/queries", () => ({
  useCrowding: (line: string) => ({
    isPending: false,
    isFetching: false,
    error: null,
    data: { data: { readings: realtimeReadings.filter((reading) => reading.line === line) } },
    refetch: () => undefined,
  }),
  useCrowdForecast: (line: string) => ({
    isPending: false,
    isFetching: false,
    error: null,
    data: { data: { readings: forecastReadings.filter((reading) => reading.line === line) } },
    refetch: () => undefined,
  }),
}));

describe("crowding page", () => {
  it.each([
    ["Realtime", false, "No crowd readings are currently available."],
    ["Forecast", true, "No crowd forecasts are currently available."],
  ] as const)("keeps the %s train line selector in the panel header", async (mode, isForecast, emptyMessage) => {
    const user = userEvent.setup();
    render(<CrowdingPage isForecast={isForecast} />);

    const heading = screen.getByRole("heading", { name: `MRT/LRT Station Crowd ${mode}` });
    const selector = screen.getByRole("combobox", { name: "Select train line" });

    expect(heading.closest("header")).toContainElement(selector);
    expect(selector).toHaveValue("CCL");
    await user.selectOptions(selector, "DTL");
    expect(screen.getByText(emptyMessage)).toBeInTheDocument();

    await user.selectOptions(selector, "CCL");
    expect(screen.getByText("CC1 Dhoby Ghaut")).toBeInTheDocument();
  });

  it("shows one colour cell per station and centres the reporting period", () => {
    render(<CrowdingPage />);

    expect(screen.getByText("08:00–08:10").closest(".crowd-realtime-period")).toBeTruthy();
    expect(screen.getByText("CC1 Dhoby Ghaut")).toBeInTheDocument();
    expect(screen.getByText("CC2 Bras Basah")).toBeInTheDocument();
    expect(screen.queryByText("08:10–08:20")).not.toBeInTheDocument();
    expect(screen.queryByText("Station")).not.toBeInTheDocument();
    expect(document.querySelectorAll(".crowd-realtime-row .crowd-cell")).toHaveLength(2);
  });

  it("shows station names and crowd status on the forecast grid", () => {
    render(<CrowdingPage isForecast />);

    expect(screen.getByText("CC1 Dhoby Ghaut")).toBeInTheDocument();
    expect(screen.getByText("CC2 Bras Basah")).toBeInTheDocument();
    expect(screen.getByLabelText("CC1 Dhoby Ghaut 08:00: low")).toHaveClass(
      "crowd-low",
    );
    expect(screen.getByLabelText("CC2 Bras Basah 08:00: high")).toHaveClass(
      "crowd-high",
    );
    expect(screen.getByText("08:00")).toBeInTheDocument();
    expect(screen.getByText("08:10")).toBeInTheDocument();
    expect(screen.getByText("Station")).toBeInTheDocument();
    expect(screen.getByText("Forecast for 12 September 2026")).toBeInTheDocument();
  });
});
