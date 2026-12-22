import { render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import type { TimeSeriesPoint } from "../api/schema";
import { TimeSeriesChart } from "../components/TimeSeriesChart";

vi.mock("plotly.js-basic-dist-min", () => ({ default: {} }));
vi.mock("react-plotly.js/factory", () => ({
  default: () => () => null,
}));

const emptyDataCases: Array<{
  description: string;
  points: TimeSeriesPoint[];
}> = [
  { description: "an empty series", points: [] },
  {
    description: "series without plottable values",
    points: [{ timestamp: "", value: 4 }],
  },
  {
    description: "series with non-finite values",
    points: [{ timestamp: "2026-01-01T00:00:00Z", value: Number.NaN }],
  },
];

describe("TimeSeriesChart", () => {
  it.each(emptyDataCases)("shows an empty state for $description", ({ points }) => {
    render(
      <TimeSeriesChart
        points={points}
        title="UV index"
        height={180}
      />,
    );

    expect(screen.getByRole("status")).toHaveTextContent("Data not available");
    expect(document.querySelector(".plot")).not.toBeInTheDocument();
  });
});
