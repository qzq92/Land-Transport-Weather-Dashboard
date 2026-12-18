import { describe, expect, it } from "vitest";
import { busLocationPoints } from "../utils/busLocations";

describe("bus location map points", () => {
  it("creates labelled map points and collapses repeated position reports", () => {
    const points = busLocationPoints([
      {
        id: "stop-01012-36-0",
        serviceNo: "36",
        operator: "GAS",
        stopCode: "01012",
        visit: {
          minutes: 5,
          type: "DD",
          latitude: 1.31,
          longitude: 103.82,
        },
      },
      {
        id: "stop-01012-36-1",
        serviceNo: "36",
        stopCode: "01012",
        visit: {
          minutes: 8,
          latitude: 1.31,
          longitude: 103.82,
        },
      },
      {
        id: "route-36-direction-2",
        serviceNo: "36",
        operator: "GAS",
        direction: "2",
        visit: {
          minutes: 0,
          latitude: 1.32,
          longitude: 103.83,
        },
      },
    ]);

    expect(points).toEqual([
      {
        id: "stop-01012-36-0",
        name: "Bus 36",
        serviceNo: "36",
        operator: "GAS",
        latitude: 1.31,
        longitude: 103.82,
        category: "bus-locations",
        value: "5 min",
        detail: "Double deck · Reported near stop 01012",
      },
      {
        id: "route-36-direction-2",
        name: "Bus 36",
        serviceNo: "36",
        operator: "GAS",
        direction: "2",
        latitude: 1.32,
        longitude: 103.83,
        category: "bus-locations",
        value: "Arr",
        detail: "Latest location reported by LTA",
      },
    ]);
  });

  it("skips missing, invalid, and unavailable coordinates", () => {
    const points = busLocationPoints([
      {
        id: "missing",
        serviceNo: "36",
        visit: { minutes: null },
      },
      {
        id: "unavailable",
        serviceNo: "36",
        visit: { minutes: null, latitude: 0, longitude: 0 },
      },
      {
        id: "invalid",
        serviceNo: "36",
        visit: { minutes: null, latitude: Number.NaN, longitude: 103.82 },
      },
    ]);

    expect(points).toEqual([]);
  });
});
