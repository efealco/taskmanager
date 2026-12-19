import { apiErrorMessage } from "../api/client";
import type { TriageRun, TriageSuggestion } from "../api/types";
import { useDecideSuggestion, useStartTriage, useTriageRuns } from "../hooks/useAi";

interface Props {
  projectId: number;
}

function latestRun(runs: TriageRun[] | undefined): TriageRun | undefined {
  return runs?.[0];
}

function describe(suggestion: TriageSuggestion): string {
  const label = suggestion.field === "due_date" ? "due date" : suggestion.field;
  return `${suggestion.task.title}: ${label} → ${suggestion.proposed_value}`;
}

/** Runs the triage agent and lets a human approve or reject each proposed change. */
export default function TriagePanel({ projectId }: Props) {
  const runs = useTriageRuns(projectId);
  const start = useStartTriage(projectId);
  const decide = useDecideSuggestion(projectId);

  const run = latestRun(runs.data);
  const inFlight = run?.status === "pending" || run?.status === "running";
  const pending = run?.suggestions.filter((s) => s.decision === "pending") ?? [];

  return (
    <section className="ai-panel" aria-labelledby="triage-heading">
      <div className="section-header">
        <h2 id="triage-heading">Triage</h2>
        <button className="btn-primary" onClick={() => { start.mutate(); }} disabled={start.isPending || inFlight}>
          {inFlight ? "Triage running…" : "Run triage"}
        </button>
      </div>
      <p className="hint">
        Claude looks for stale or misprioritised tasks and suggests changes. Nothing changes until you approve it.
      </p>
      {start.isError && <p className="error-msg">{apiErrorMessage(start.error, "Could not start triage.")}</p>}
      {runs.isError && <p className="error-msg">{apiErrorMessage(runs.error, "Could not load triage runs.")}</p>}
      {run?.status === "failed" && <p className="error-msg">Triage failed: {run.error}</p>}
      {run?.status === "succeeded" && run.summary && <p className="summary-text">{run.summary}</p>}

      {run && run.status !== "pending" && run.status !== "running" && pending.length === 0 && (
        <p className="empty-col">No pending suggestions.</p>
      )}

      {pending.length > 0 && (
        <ul className="suggestion-list">
          {pending.map((suggestion) => (
            <li key={suggestion.id} className="suggestion">
              <div>
                <strong>{describe(suggestion)}</strong>
                <p className="hint">{suggestion.reason}</p>
              </div>
              <div className="suggestion-actions">
                <button
                  className="btn-primary"
                  onClick={() => { decide.mutate({ id: suggestion.id, approve: true }); }}
                  disabled={decide.isPending}
                >
                  Approve
                </button>
                <button
                  className="btn-ghost"
                  onClick={() => { decide.mutate({ id: suggestion.id, approve: false }); }}
                  disabled={decide.isPending}
                >
                  Reject
                </button>
              </div>
            </li>
          ))}
        </ul>
      )}
      {decide.isError && <p className="error-msg">{apiErrorMessage(decide.error, "Could not record decision.")}</p>}
    </section>
  );
}
