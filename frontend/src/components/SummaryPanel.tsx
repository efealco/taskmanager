import { useEffect, useReducer, useRef } from "react";
import { aiApi, summaryStreamUrl } from "../api/ai";
import { apiErrorMessage } from "../api/client";
import { initialSummaryState, parseSseData, summaryReducer } from "../lib/summary";

interface Props {
  projectId: number;
}

/** Streams a Claude status summary over Server-Sent Events. */
export default function SummaryPanel({ projectId }: Props) {
  const [state, dispatch] = useReducer(summaryReducer, initialSummaryState);
  const sourceRef = useRef<EventSource | null>(null);

  const closeStream = () => {
    sourceRef.current?.close();
    sourceRef.current = null;
  };

  // Close any open stream when the panel unmounts or the project changes.
  useEffect(() => closeStream, [projectId]);

  const start = async () => {
    closeStream();
    dispatch({ type: "start" });
    let ticket: string;
    try {
      ticket = (await aiApi.summaryTicket(projectId)).data.ticket;
    } catch (err) {
      dispatch({ type: "error", message: apiErrorMessage(err, "Could not start the summary.") });
      return;
    }

    const source = new EventSource(summaryStreamUrl(projectId, ticket));
    sourceRef.current = source;
    source.addEventListener("delta", (event: MessageEvent<string>) => {
      const parsed = parseSseData(event.data);
      if (parsed) dispatch({ type: "delta", text: parsed.text });
    });
    source.addEventListener("done", () => {
      dispatch({ type: "done" });
      closeStream();
    });
    source.addEventListener("error", (event: Event) => {
      // Server-sent error events carry a JSON body; a transport failure does not.
      const data = "data" in event && typeof event.data === "string" ? event.data : "";
      let message = "The summary stream was interrupted.";
      try {
        const parsed: unknown = JSON.parse(data);
        if (typeof parsed === "object" && parsed !== null && "message" in parsed && typeof parsed.message === "string") {
          message = parsed.message;
        }
      } catch {
        // keep the generic message
      }
      dispatch({ type: "error", message });
      closeStream();
    });
  };

  return (
    <section className="ai-panel" aria-labelledby="summary-heading">
      <div className="section-header">
        <h2 id="summary-heading">Status summary</h2>
        <button className="btn-primary" onClick={() => void start()} disabled={state.status === "streaming"}>
          {state.status === "streaming" ? "Writing…" : "Generate summary"}
        </button>
      </div>
      {state.status === "idle" && <p className="hint">Claude reads this project's tasks and writes a short status report.</p>}
      {state.error && <p className="error-msg">{state.error}</p>}
      {state.text && <div className="summary-text" aria-live="polite">{state.text}</div>}
    </section>
  );
}
