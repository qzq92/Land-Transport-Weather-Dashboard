import { render, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";
import DataGovVisualisePage from "../pages/DataGovVisualisePage";

vi.mock("../components/MapView", () => ({
  MapView: ({ ariaLabel }: { ariaLabel?: string }) => (
    <div role="region" aria-label={ariaLabel} data-testid="base-map" />
  ),
}));

describe("data.gov.sg visualisation page", () => {
  it("shows a searchable base map and an empty visualisation panel by default", () => {
    const { container } = render(
      <MemoryRouter>
        <DataGovVisualisePage />
      </MemoryRouter>,
    );

    expect(
      screen.getByRole("heading", {
        name: "Ask and Visualise Data.Gov datasets",
      }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("searchbox", { name: "Search Data.gov.sg datasets" }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("region", {
        name: "Singapore base map for data.gov.sg dataset exploration",
      }),
    ).toBeInTheDocument();
    expect(
      screen.getByRole("heading", { name: "Visualisation dashboard" }),
    ).toBeInTheDocument();
    expect(
      container.querySelector(".dataset-visualisation-canvas"),
    ).toBeEmptyDOMElement();
  });
});
