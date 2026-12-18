import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { BusArrival } from "../api/schema";
import { BusArrivalQueue } from "../components/BusArrivalQueue";

describe("BusArrivalQueue", () => {
  it("orders service arrows by soonest arrival and puts missing estimates last", () => {
    const arrivals: BusArrival[] = [
      { service_no: "12", visits: [{ minutes: 5 }] },
      { service_no: "2", visits: [{ minutes: 1 }] },
      { service_no: "21", visits: [{ minutes: null }] },
    ];

    render(<BusArrivalQueue arrivals={arrivals} />);

    const queue = screen.getByRole("list", {
      name: "Bus services ordered by next arrival",
    });
    const entries = within(queue).getAllByRole("listitem");

    expect(
      entries.map(
        (entry) => entry.querySelector(".bus-service-number")?.textContent,
      ),
    ).toEqual(["2", "12", "21"]);
    expect(within(entries[0]).getByText("2")).toHaveClass(
      "bus-service-number",
      "is-arrow",
    );
    expect(within(entries[0]).getByText("1 min")).toBeInTheDocument();
    expect(
      within(entries[2]).getByText("No Est. Available"),
    ).toBeInTheDocument();
  });
});
