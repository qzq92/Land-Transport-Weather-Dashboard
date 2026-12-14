import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { BusServiceNumber } from "../components/BusServiceNumber";
import {
  BUS_OPERATOR_CONFIG,
  getBusOperatorConfig,
} from "../config/busOperators";

describe("bus operator configuration", () => {
  it.each([
    ["SBST", "SBS Transit", "#781D7E"],
    ["SMRT", "SMRT Buses", "#EE2E24"],
    ["GAS", "Go-Ahead Singapore", "#FFC20E"],
    ["TTS", "Tower Transit", "#87B540"],
  ])("configures %s with its primary brand color", (code, name, color) => {
    const config = getBusOperatorConfig(code);

    expect(config.name).toBe(name);
    expect(config.brandColor).toBe(color);
    expect(BUS_OPERATOR_CONFIG[code]).toBe(config);
  });

  it("uses the operator configuration on a service-number badge", () => {
    render(<BusServiceNumber operator="GAS" serviceNo="36" />);

    const badge = screen.getByText("36");
    expect(badge).toHaveAttribute("data-operator", "GAS");
    expect(badge).toHaveAttribute("title", "Operated by Go-Ahead Singapore");
    expect(
      badge.style.getPropertyValue("--bus-operator-color"),
    ).toBe("#FFC20E");
    expect(
      badge.style.getPropertyValue("--bus-operator-text"),
    ).toBe("#2B2100");
  });

  it("keeps the existing default color when operator data is unavailable", () => {
    render(<BusServiceNumber serviceNo="999" />);

    const badge = screen.getByText("999");
    expect(badge).toHaveAttribute("data-operator", "UNKNOWN");
    expect(
      badge.style.getPropertyValue("--bus-operator-color"),
    ).toBe("#4169E1");
  });
});
