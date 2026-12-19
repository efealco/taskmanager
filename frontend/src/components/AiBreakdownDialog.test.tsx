import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, describe, expect, it, vi } from "vitest";
import { aiApi } from "../api/ai";
import type { BreakdownPreview } from "../api/types";
import { renderWithClient } from "../test/utils";
import AiBreakdownDialog from "./AiBreakdownDialog";

const preview: BreakdownPreview = {
  goal: "Launch pricing page",
  tasks: [
    { title: "Design pricing table", description: "Three plans", priority: "high", estimate_hours: 3, depends_on: [] },
    { title: "Wire checkout", description: "", priority: "medium", estimate_hours: 5, depends_on: [0] },
    { title: "Write release notes", description: "", priority: "low", estimate_hours: 1, depends_on: [0, 1] },
  ],
};

afterEach(() => {
  vi.restoreAllMocks();
});

describe("AiBreakdownDialog", () => {
  it("generates a preview, lets the user deselect a task, and applies the rest", async () => {
    vi.spyOn(aiApi, "breakdown").mockResolvedValue({ data: preview } as never);
    const apply = vi.spyOn(aiApi, "applyBreakdown").mockResolvedValue({
      data: { created: [{ id: 1, title: "x", priority: "high" }, { id: 2, title: "y", priority: "low" }] },
    } as never);
    const onClose = vi.fn();
    renderWithClient(<AiBreakdownDialog projectId={7} onClose={onClose} />);

    await userEvent.type(screen.getByLabelText("Describe the goal"), "Launch the new pricing page");
    await userEvent.click(screen.getByRole("button", { name: "Generate preview" }));
    expect(await screen.findByDisplayValue("Design pricing table")).toBeInTheDocument();
    expect(aiApi.breakdown).toHaveBeenCalledWith(7, "Launch the new pricing page");

    // Untick the first task. The remaining tasks must keep valid dependencies.
    await userEvent.click(screen.getByRole("checkbox", { name: "Include Design pricing table" }));
    await userEvent.click(screen.getByRole("button", { name: "Create 2 tasks" }));

    await waitFor(() => { expect(apply).toHaveBeenCalledTimes(1); });
    const sent = apply.mock.calls[0]?.[1] ?? [];
    expect(sent.map((d) => d.title)).toEqual(["Wire checkout", "Write release notes"]);
    expect(sent[1]?.depends_on).toEqual([0]);
    expect(await screen.findByText("Created 2 tasks.")).toBeInTheDocument();
  });

  it("shows the server message when generation fails", async () => {
    vi.spyOn(aiApi, "breakdown").mockRejectedValue(
      Object.assign(new Error("failed"), {
        isAxiosError: true,
        response: { data: { detail: "The model declined to answer this request." } },
      }),
    );
    renderWithClient(<AiBreakdownDialog projectId={1} onClose={vi.fn()} />);
    fireEvent.change(screen.getByLabelText("Describe the goal"), { target: { value: "Something reasonable" } });
    await userEvent.click(screen.getByRole("button", { name: "Generate preview" }));
    expect(await screen.findByText("The model declined to answer this request.")).toBeInTheDocument();
  });
});
