import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";
import { AssistantPanel } from "../components/AssistantPanel";

describe("AssistantPanel", () => {
  it("shows that the assistant is in development", () => {
    render(<AssistantPanel />);
    fireEvent.click(screen.getByRole("button", { name: /ask assistant/i }));

    expect(screen.getByText("In development")).toBeInTheDocument();
    expect(screen.queryByRole("textbox")).not.toBeInTheDocument();
  });
});
