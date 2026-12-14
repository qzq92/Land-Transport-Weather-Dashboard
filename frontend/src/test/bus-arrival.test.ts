import { describe, expect, it } from "vitest";
import {
  busTypeLabel,
  formatBusArrival,
} from "../utils/busArrival";

const cases: Array<[number | null | undefined, string]> = [
  [null, "No Est. Available"],
  [undefined, "No Est. Available"],
  [0, "Arr"],
  [5, "5 min"],
];

const typeCases: Array<[string | undefined, string | null]> = [
  ["SD", "Single deck"],
  ["DD", "Double deck"],
  ["BD", "Bendy"],
  [undefined, null],
  ["", null],
];

describe("formatBusArrival", () => {
  it.each(cases)("formats %s as %s", (minutes, expected) => {
    expect(formatBusArrival(minutes)).toBe(expected);
  });
});

describe("bus arrival indicators", () => {
  it.each(typeCases)("maps bus type %s to %s", (type, expected) => {
    expect(busTypeLabel(type)).toBe(expected);
  });
});
