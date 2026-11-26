import { FormEvent, useId, useState } from "react";
import { ApiError, api } from "../api/client";

interface ChatLine {
  role: "user" | "assistant";
  text: string;
  toolsUsed?: string[];
  stale?: boolean;
}

/**
 * Floating assistant drawer backed by `/api/v1/assistant/chat`.
 */
export function AssistantPanel() {
  const [open, setOpen] = useState(false);
  const [input, setInput] = useState("");
  const [pending, setPending] = useState(false);
  const [disabledMessage, setDisabledMessage] = useState<string | null>(null);
  const [lines, setLines] = useState<ChatLine[]>([
    {
      role: "assistant",
      text: "Ask about bus arrivals, weather, PSI, taxis, MRT status, healthcare waits, or nearby facilities.",
    },
  ]);
  const inputId = useId();
  const panelId = useId();

  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const message = input.trim();
    if (!message || pending) return;

    setInput("");
    setLines((current) => [...current, { role: "user", text: message }]);
    setPending(true);
    setDisabledMessage(null);

    try {
      const result = await api.assistantChat({ message });
      setLines((current) => [
        ...current,
        {
          role: "assistant",
          text: result.reply,
          toolsUsed: result.tools_used,
          stale: Boolean(result.meta?.stale),
        },
      ]);
    } catch (error) {
      if (error instanceof ApiError && error.status === 503) {
        setDisabledMessage(
          error.message ||
            "Assistant is not enabled on this deployment. Set BACKEND_ASSISTANT_ENABLED=true.",
        );
        setLines((current) => [
          ...current,
          {
            role: "assistant",
            text: "The assistant is not available on this server.",
          },
        ]);
      } else {
        const detail =
          error instanceof ApiError ? error.message : "Something went wrong.";
        setLines((current) => [
          ...current,
          { role: "assistant", text: detail },
        ]);
      }
    } finally {
      setPending(false);
    }
  };

  return (
    <div className="assistant-root">
      <button
        type="button"
        className="assistant-toggle"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((value) => !value)}
      >
        {open ? "Close assistant" : "Ask assistant"}
      </button>

      {open ? (
        <section
          id={panelId}
          className="assistant-panel"
          aria-label="Transport and weather assistant"
        >
          <header className="assistant-header">
            <strong>Data assistant</strong>
            <span>Live LTA, weather, and healthcare tools</span>
          </header>

          {disabledMessage ? (
            <p className="assistant-note" role="status">
              {disabledMessage}
            </p>
          ) : null}

          <div className="assistant-thread" role="log" aria-live="polite">
            {lines.map((line, index) => (
              <article
                key={`${line.role}-${index}`}
                className={`assistant-line assistant-line--${line.role}`}
              >
                <p>{line.text}</p>
                {line.role === "assistant" && line.toolsUsed?.length ? (
                  <details className="assistant-sources">
                    <summary>Sources</summary>
                    <ul>
                      {line.toolsUsed.map((tool) => (
                        <li key={tool}>{tool}</li>
                      ))}
                    </ul>
                    {line.stale ? (
                      <p className="assistant-stale">Cached data may be slightly delayed.</p>
                    ) : null}
                  </details>
                ) : null}
              </article>
            ))}
            {pending ? (
              <p className="assistant-pending" role="status">
                Fetching live data…
              </p>
            ) : null}
          </div>

          <form className="assistant-form" onSubmit={submit}>
            <label className="visually-hidden" htmlFor={inputId}>
              Question
            </label>
            <textarea
              id={inputId}
              rows={2}
              value={input}
              onChange={(event) => setInput(event.target.value)}
              placeholder="Example: Bus arrivals at stop 01012"
              disabled={pending}
            />
            <button type="submit" disabled={pending || !input.trim()}>
              Send
            </button>
          </form>
        </section>
      ) : null}
    </div>
  );
}
