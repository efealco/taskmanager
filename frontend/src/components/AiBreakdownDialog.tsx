import { useState, type SyntheticEvent } from "react";
import { apiErrorMessage } from "../api/client";
import type { BreakdownPreview, TaskPriority } from "../api/types";
import { useApplyBreakdown, useBreakdown } from "../hooks/useAi";
import { selectDrafts } from "../lib/drafts";

interface Props {
  projectId: number;
  onClose: () => void;
}

const PRIORITIES: TaskPriority[] = ["low", "medium", "high", "critical"];

export default function AiBreakdownDialog({ projectId, onClose }: Props) {
  const [goal, setGoal] = useState("");
  const [preview, setPreview] = useState<BreakdownPreview | null>(null);
  const [included, setIncluded] = useState<boolean[]>([]);
  const [drafts, setDrafts] = useState<BreakdownPreview["tasks"]>([]);
  const [applied, setApplied] = useState<number | null>(null);
  const breakdown = useBreakdown(projectId);
  const apply = useApplyBreakdown(projectId);

  const handleGenerate = (e: SyntheticEvent<HTMLFormElement>) => {
    e.preventDefault();
    breakdown.mutate(goal, {
      onSuccess: (data) => {
        setPreview(data);
        setDrafts(data.tasks);
        setIncluded(data.tasks.map(() => true));
      },
    });
  };

  const handleApply = () => {
    const selected = selectDrafts(drafts, included);
    apply.mutate(selected, { onSuccess: (result) => { setApplied(result.created.length); } });
  };

  const updateDraft = (index: number, patch: Partial<BreakdownPreview["tasks"][number]>) => { setDrafts((current) => current.map((d, i) => (i === index ? { ...d, ...patch } : d))); };

  const toggle = (index: number) => { setIncluded((current) => current.map((on, i) => (i === index ? !on : on))); };

  const selectedCount = included.filter(Boolean).length;
  const errorMessage = breakdown.isError
    ? apiErrorMessage(breakdown.error, "Could not generate tasks.")
    : apply.isError
      ? apiErrorMessage(apply.error, "Could not create tasks.")
      : null;

  return (
    <div className="modal-backdrop" role="presentation">
      <div className="modal" role="dialog" aria-modal="true" aria-labelledby="ai-breakdown-title">
        <div className="modal-header">
          <h3 id="ai-breakdown-title">Generate tasks with Claude</h3>
          <button className="btn-ghost" onClick={onClose} aria-label="Close">×</button>
        </div>

        {applied !== null ? (
          <div className="modal-body">
            <p className="success-msg">Created {applied} task{applied === 1 ? "" : "s"}.</p>
            <div className="modal-actions">
              <button className="btn-primary" onClick={onClose}>Done</button>
            </div>
          </div>
        ) : !preview ? (
          <form className="modal-body" onSubmit={handleGenerate}>
            <label htmlFor="ai-goal">Describe the goal</label>
            <textarea
              id="ai-goal"
              rows={4}
              minLength={10}
              maxLength={2000}
              value={goal}
              onChange={(e) => { setGoal(e.target.value); }}
              placeholder="e.g. Launch a pricing page with three plans and a checkout flow"
              required
            />
            <p className="hint">Claude proposes 3 to 10 tasks. You review them before anything is created.</p>
            {errorMessage && <p className="error-msg">{errorMessage}</p>}
            <div className="modal-actions">
              <button type="button" className="btn-ghost" onClick={onClose}>Cancel</button>
              <button type="submit" className="btn-primary" disabled={breakdown.isPending}>
                {breakdown.isPending ? "Generating…" : "Generate preview"}
              </button>
            </div>
          </form>
        ) : (
          <div className="modal-body">
            <p className="hint">Review the proposal. Untick anything you do not want.</p>
            <ul className="draft-list">
              {drafts.map((draft, index) => (
                <li key={index} className={included[index] ? "draft" : "draft draft-off"}>
                  <label className="draft-toggle">
                    <input
                      type="checkbox"
                      checked={included[index] ?? false}
                      onChange={() => { toggle(index); }}
                      aria-label={`Include ${draft.title}`}
                    />
                  </label>
                  <div className="draft-body">
                    <input
                      className="draft-title"
                      value={draft.title}
                      onChange={(e) => { updateDraft(index, { title: e.target.value }); }}
                      aria-label="Task title"
                    />
                    <div className="draft-meta">
                      <select
                        value={draft.priority}
                        onChange={(e) => { updateDraft(index, { priority: e.target.value as TaskPriority }); }}
                        aria-label="Priority"
                      >
                        {PRIORITIES.map((p) => (
                          <option key={p} value={p}>{p}</option>
                        ))}
                      </select>
                      <span>~{draft.estimate_hours} h</span>
                      {draft.depends_on.length > 0 && (
                        <span>after {draft.depends_on.map((d) => drafts[d]?.title ?? `#${d}`).join(", ")}</span>
                      )}
                    </div>
                    {draft.description && <p className="draft-desc">{draft.description}</p>}
                  </div>
                </li>
              ))}
            </ul>
            {errorMessage && <p className="error-msg">{errorMessage}</p>}
            <div className="modal-actions">
              <button type="button" className="btn-ghost" onClick={() => { setPreview(null); }}>Back</button>
              <button
                type="button"
                className="btn-primary"
                onClick={handleApply}
                disabled={selectedCount === 0 || apply.isPending}
              >
                {apply.isPending ? "Creating…" : `Create ${selectedCount} task${selectedCount === 1 ? "" : "s"}`}
              </button>
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
