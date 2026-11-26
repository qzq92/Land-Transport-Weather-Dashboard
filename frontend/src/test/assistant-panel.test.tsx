import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { AssistantPanel } from "../components/AssistantPanel";
import { api } from "../api/client";

vi.mock("../api/client", async (importOriginal) => {
  const actual = await importOriginal<typeof import("../api/client")>();
  return {
    ...actual,
    api: {
      ...actual.api,
      assistantChat: vi.fn(),
    },
  };
});

describe("AssistantPanel", () => {
  it("shows a stale note when the API reports cached data", async () => {
    vi.mocked(api.assistantChat).mockResolvedValue({
      reply: "MRT is operating normally.",
      tools_used: ["train_alerts"],
      meta: { stale: true, cached: true, llm_used: false },
    });

    render(<AssistantPanel />);
    fireEvent.click(screen.getByRole("button", { name: /ask assistant/i }));

    fireEvent.change(screen.getByLabelText(/question/i), {
      target: { value: "Any MRT disruption?" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^send$/i }));

    await waitFor(() =>
      expect(screen.getByText(/MRT is operating normally/i)).toBeInTheDocument(),
    );
    fireEvent.click(screen.getByText(/sources/i));
    expect(
      screen.getByText(/cached data may be slightly delayed/i),
    ).toBeInTheDocument();
  });

  it("shows disabled guidance when the assistant returns 503", async () => {
    const { ApiError } = await import("../api/client");
    vi.mocked(api.assistantChat).mockRejectedValue(
      new ApiError("Assistant is not enabled on this deployment", 503),
    );

    render(<AssistantPanel />);
    fireEvent.click(screen.getByRole("button", { name: /ask assistant/i }));
    fireEvent.change(screen.getByLabelText(/question/i), {
      target: { value: "PSI now" },
    });
    fireEvent.click(screen.getByRole("button", { name: /^send$/i }));

    await waitFor(() =>
      expect(
        screen.getByText(/assistant is not enabled/i, { exact: false }),
      ).toBeInTheDocument(),
    );
  });
});
