import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { aiApi } from "../api/ai";
import type { TriageRun } from "../api/types";
import { renderWithClient } from "../test/utils";
import TriagePanel from "./TriagePanel";

const run: TriageRun = {
  id: 11,
  status: "succeeded",
  summary: "One change proposed.",
  error: "",
  iterations: 3,
  created_at: "2030-01-01T00:00:00Z",
  finished_at: "2030-01-01T00:01:00Z",
  suggestions: [
    {
      id: 5,
      run: 11,
      task: { id: 9, title: "Fix login", status: "todo", priority: "low" },
      field: "priority",
      proposed_value: "critical",
      reason: "Blocks every customer.",
      decision: "pending",
      created_at: "2030-01-01T00:00:30Z",
      decided_at: null,
    },
  ],
};

afterEach(() => {
  vi.restoreAllMocks();
});

describe("TriagePanel", () => {
  it("lists pending suggestions and approves one", async () => {
    vi.spyOn(aiApi, "triageRuns").mockResolvedValue({
      data: { count: 1, next: null, previous: null, results: [run] },
    } as never);
    const approve = vi.spyOn(aiApi, "approve").mockResolvedValue({ data: {} } as never);
    renderWithClient(<TriagePanel projectId={2} />);

    expect(await screen.findByText("Fix login: priority → critical")).toBeInTheDocument();
    expect(screen.getByText("Blocks every customer.")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Approve" }));
    await waitFor(() => { expect(approve).toHaveBeenCalledWith(2, 5); });
  });

  it("starts a run when asked", async () => {
    vi.spyOn(aiApi, "triageRuns").mockResolvedValue({
      data: { count: 0, next: null, previous: null, results: [] },
    } as never);
    const start = vi.spyOn(aiApi, "startTriage").mockResolvedValue({ data: { ...run, status: "pending" } } as never);
    renderWithClient(<TriagePanel projectId={2} />);
    await userEvent.click(await screen.findByRole("button", { name: "Run triage" }));
    await waitFor(() => { expect(start).toHaveBeenCalledWith(2); });
  });
});
