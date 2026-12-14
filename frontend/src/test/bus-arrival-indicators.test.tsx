import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { BusVisit } from "../api/schema";
import {
  BusArrivalChip,
  BusTypeIcon,
} from "../components/BusArrivalIndicators";

const loadCases: Array<[BusVisit["load"], string, string]> = [
  ["seats", "load-seats", "Seats available"],
  ["standing", "load-standing", "Standing available"],
  ["limited", "load-limited", "Limited standing"],
  [undefined, "load-unknown", "Load unavailable"],
];

describe("bus arrival indicator components", () => {
  it.each([
    ["SD", "Single deck"],
    ["DD", "Double deck"],
    ["BD", "Bendy"],
  ])("renders the %s vehicle icon", (type, label) => {
    render(<BusTypeIcon type={type} />);

    expect(screen.getByRole("img", { name: label })).toBeInTheDocument();
  });

  it.each(loadCases)(
    "renders the %s load state on its arrival chip",
    (load, className, label) => {
      render(<BusArrivalChip visit={{ minutes: 5, load }} />);

      const chip = screen.getByText("5 min").parentElement;
      expect(chip).toHaveClass("bus-time-chip", className);
      expect(chip).toHaveAttribute("title", label);
      expect(chip).toHaveTextContent(label);
    },
  );

  it("places the wheelchair icon after the bus type for each WAB bus", () => {
    const { rerender } = render(
      <BusArrivalChip
        visit={{
          minutes: 3,
          load: "seats",
          type: "DD",
          wheelchair: true,
        }}
      />,
    );

    const icons = screen.getAllByRole("img");
    expect(icons).toHaveLength(2);
    expect(icons[0]).toHaveAccessibleName("Double deck");
    expect(icons[1]).toHaveAccessibleName("Wheelchair accessible");

    rerender(
      <BusArrivalChip
        visit={{
          minutes: 3,
          load: "seats",
          type: "DD",
          wheelchair: false,
        }}
      />,
    );

    expect(screen.getAllByRole("img")).toHaveLength(1);
    expect(
      screen.queryByRole("img", { name: "Wheelchair accessible" }),
    ).not.toBeInTheDocument();
  });
});
