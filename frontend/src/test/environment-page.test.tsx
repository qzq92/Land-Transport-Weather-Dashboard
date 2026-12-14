import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";
import EnvironmentPage from "../pages/EnvironmentPage";

vi.mock("../api/queries", () => ({
  useEnvironment: () => ({
    isPending: false,
    isFetching: false,
    error: null,
    data: {
      data: {
        metrics: [],
        regions: [],
        uv_index: [],
        clusters: [
          {
            id: "zika-1",
            disease: "zika",
            location: "Yishun Street 11",
            cases: 2,
            latitude: 1.43,
            longitude: 103.83,
          },
          {
            id: "dengue-1",
            disease: "dengue",
            location: "Bedok North",
            cases: 12,
            latitude: 1.33,
            longitude: 103.93,
          },
        ],
      },
    },
    refetch: () => undefined,
  }),
}));

vi.mock("../components/MapView", () => ({
  MapView: ({ height }: { height?: number }) => (
    <div data-height={height} data-testid="environment-map" />
  ),
}));

vi.mock("../components/TimeSeriesChart", () => ({
  TimeSeriesChart: ({ height }: { height?: number }) => (
    <div data-height={height} data-testid="uv-chart" />
  ),
}));

describe("environment cluster lists", () => {
  it("keeps the map tall and the exposure chart compact", () => {
    render(<EnvironmentPage />);

    expect(screen.getByTestId("environment-map")).toHaveAttribute(
      "data-height",
      "640",
    );
    expect(screen.getByTestId("uv-chart")).toHaveAttribute("data-height", "180");
  });

  it("places exposure above PSI in the rail beside the map", () => {
    render(<EnvironmentPage />);

    const exposureHeading = screen.getByRole("heading", {
      name: "UV index through the day",
    });
    const psiHeading = screen.getByRole("heading", {
      name: "Air quality (PSI)",
    });
    expect(exposureHeading.closest(".environment-right-rail")).toBe(
      psiHeading.closest(".environment-right-rail"),
    );
    expect(
      exposureHeading.compareDocumentPosition(psiHeading)
        & Node.DOCUMENT_POSITION_FOLLOWING,
    ).toBeTruthy();
  });

  it("shows dengue and zika cluster lists without enabling map layers", () => {
    render(<EnvironmentPage />);

    expect(
      screen.getByRole("heading", { name: "Zika clusters" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Dengue clusters" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Yishun Street 11")).toBeInTheDocument();
    expect(screen.getByText("Bedok North")).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Hide 24H PSI regions" }),
    ).toHaveAttribute("aria-pressed", "true");
    expect(screen.getByRole("button", { name: "Show Zika clusters" })).toHaveAttribute(
      "aria-pressed",
      "false",
    );
    expect(
      screen.getByRole("button", { name: "Show Dengue clusters" }),
    ).toHaveAttribute("aria-pressed", "false");
  });

  it("toggles 24-hour PSI regions by their displayed label", async () => {
    const user = userEvent.setup();
    render(<EnvironmentPage />);

    await user.click(
      screen.getByRole("button", { name: "Hide 24H PSI regions" }),
    );

    expect(
      screen.getByRole("button", { name: "Show 24H PSI regions" }),
    ).toHaveAttribute("aria-pressed", "false");
  });

  it("keeps cluster lists visible after map layers are toggled", async () => {
    const user = userEvent.setup();
    render(<EnvironmentPage />);

    await user.click(screen.getByRole("button", { name: "Show Zika clusters" }));
    await user.click(screen.getByRole("button", { name: "Show Dengue clusters" }));
    await user.click(screen.getByRole("button", { name: "Show Zika clusters" }));
    await user.click(screen.getByRole("button", { name: "Show Dengue clusters" }));

    expect(
      screen.getByRole("heading", { name: "Zika clusters" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Dengue clusters" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Yishun Street 11")).toBeInTheDocument();
    expect(screen.getByText("Bedok North")).toBeInTheDocument();
  });
});
