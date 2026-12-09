import { useId, useState } from "react";

/**
 * Floating placeholder for the future dashboard assistant.
 */
export function AssistantPanel() {
  const [open, setOpen] = useState(false);
  const panelId = useId();

  return (
    <div className="assistant-root">
      <button
        type="button"
        className="assistant-toggle"
        aria-expanded={open}
        aria-controls={panelId}
        onClick={() => setOpen((value) => !value)}
      >
        {open ? "Close assistant" : "Ask assistant (Feature in development)"}
      </button>

      {open ? (
        <section
          id={panelId}
          className="assistant-panel"
          aria-label="Dashboard assistant"
        >
          <header className="assistant-header">
            <strong>Data assistant</strong>
            <span>Feature preview</span>
          </header>
          <p className="assistant-note" role="status">
            Future feature — dashboard assistance is coming soon.
          </p>
        </section>
      ) : null}
    </div>
  );
}
