import { render, screen, within } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import type { BusRouteDirection } from "../api/schema";
import { BusRouteDirectionCard } from "../pages/land-transport/BusRouteDirectionCard";

const directions: BusRouteDirection[] = [
  {
    direction: "1",
    origin: "Sengkang Int",
    destination: "Toa Payoh Int",
    operator: "SBST",
    first_bus: "0530",
    last_bus: "2330",
    stops: [
      {
        code: "64009",
        name: "Sengkang Int",
        sequence: 1,
        next_arrival_minutes: 0,
        next_arrival: {
          minutes: 0,
          load: "limited",
          wheelchair: true,
          type: "DD",
        },
      },
      {
        code: "64010",
        name: "Opp Sengkang CC",
        sequence: 2,
        next_arrival_minutes: 5,
      },
    ],
  },
  {
    direction: "2",
    origin: "Toa Payoh Int",
    destination: "Sengkang Int",
    operator: "SMRT",
    stops: [
      {
        code: "52009",
        name: "Toa Payoh Int",
        sequence: 1,
        next_arrival_minutes: 7,
        next_arrival: {
          minutes: 7,
          load: "seats",
          wheelchair: false,
          type: "SD",
        },
      },
    ],
  },
];

describe("bus route direction cards", () => {
  it("renders every direction in its own container with its operator", () => {
    render(
      <>
        {directions.map((direction) => (
          <BusRouteDirectionCard
            direction={direction}
            key={direction.direction}
            serviceNo="159"
          />
        ))}
      </>,
    );

    const cards = screen.getAllByRole("article");
    expect(cards).toHaveLength(2);
    const directionOneStops = cards[0].querySelectorAll(".bus-route-stop-number");
    expect(directionOneStops).toHaveLength(2);
    expect(directionOneStops[0]).toHaveTextContent("1");
    expect(directionOneStops[1]).toHaveTextContent("2");
    expect(directionOneStops[0]).toHaveClass("is-direction-1");
    const directionTwoStops = cards[1].querySelectorAll(".bus-route-stop-number");
    expect(directionTwoStops).toHaveLength(1);
    expect(directionTwoStops[0]).toHaveTextContent("1");
    expect(directionTwoStops[0]).toHaveClass("is-direction-2");
    expect(
      within(cards[0]).getByRole("heading", {
        name: "Service 159 · Direction 1",
      }),
    ).toBeInTheDocument();
    expect(
      within(cards[0]).getByRole("group", {
        name: "Operator: SBS Transit",
      }),
    ).toBeInTheDocument();
    expect(within(cards[0]).getByText("Arr").parentElement).toHaveClass(
      "load-limited",
    );
    expect(
      within(cards[0]).getByRole("img", { name: "Double deck" }),
    ).toBeInTheDocument();
    expect(
      within(cards[0]).getByRole("img", { name: "Wheelchair accessible" }),
    ).toBeInTheDocument();

    expect(
      within(cards[1]).getByRole("group", {
        name: "Operator: SMRT Buses",
      }),
    ).toBeInTheDocument();
    expect(within(cards[1]).getByText("7 min").parentElement).toHaveClass(
      "load-seats",
    );
    expect(
      within(cards[1]).getByRole("img", { name: "Single deck" }),
    ).toBeInTheDocument();
  });
});
