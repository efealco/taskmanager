import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { aiApi } from "../api/ai";
import { renderWithClient } from "../test/utils";
import SummaryPanel from "./SummaryPanel";

type Listener = (event: { data: string }) => void;

class MockEventSource {
  static instances: MockEventSource[] = [];
  url: string;
  closed = false;
  private listeners = new Map<string, Listener[]>();

  constructor(url: string) {
    this.url = url;
    MockEventSource.instances.push(this);
  }

  addEventListener(type: string, listener: Listener) {
    this.listeners.set(type, [...(this.listeners.get(type) ?? []), listener]);
  }

  emit(type: string, data: unknown) {
    for (const listener of this.listeners.get(type) ?? []) {
      listener({ data: typeof data === "string" ? data : JSON.stringify(data) });
    }
  }

  close() {
    this.closed = true;
  }
}

beforeEach(() => {
  MockEventSource.instances = [];
  vi.stubGlobal("EventSource", MockEventSource);
  vi.spyOn(aiApi, "summaryTicket").mockResolvedValue({ data: { ticket: "t-123", expires_in: 60 } } as never);
});

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("SummaryPanel", () => {
  it("streams text from a ticket-authenticated EventSource and closes on done", async () => {
    renderWithClient(<SummaryPanel projectId={3} />);
    await userEvent.click(screen.getByRole("button", { name: "Generate summary" }));

    await waitFor(() => { expect(MockEventSource.instances).toHaveLength(1); });
    const source = MockEventSource.instances[0];
    expect(source?.url).toContain("/tasks/projects/3/ai/summary/stream/?ticket=t-123");

    act(() => {
      source?.emit("delta", { text: "Status: " });
      source?.emit("delta", { text: "on track." });
    });
    expect(await screen.findByText(/Status: on track\./)).toBeInTheDocument();

    act(() => source?.emit("done", { usage: {} }));
    expect(source?.closed).toBe(true);
    expect(screen.getByRole("button", { name: "Generate summary" })).toBeEnabled();
  });

  it("shows the server error event message and closes the stream", async () => {
    renderWithClient(<SummaryPanel projectId={3} />);
    await userEvent.click(screen.getByRole("button", { name: "Generate summary" }));
    await waitFor(() => { expect(MockEventSource.instances).toHaveLength(1); });
    const source = MockEventSource.instances[0];

    act(() => source?.emit("error", { code: "ai_refusal", message: "The model declined to answer this request." }));
    expect(await screen.findByText("The model declined to answer this request.")).toBeInTheDocument();
    expect(source?.closed).toBe(true);
  });

  it("reports a failed ticket request without opening a stream", async () => {
    vi.spyOn(aiApi, "summaryTicket").mockRejectedValue(new Error("nope"));
    renderWithClient(<SummaryPanel projectId={3} />);
    await userEvent.click(screen.getByRole("button", { name: "Generate summary" }));
    expect(await screen.findByText("Could not start the summary.")).toBeInTheDocument();
    expect(MockEventSource.instances).toHaveLength(0);
  });
});
