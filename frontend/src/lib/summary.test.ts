import { describe, expect, it } from "vitest";
import { initialSummaryState, parseSseData, summaryReducer } from "./summary";

describe("summaryReducer", () => {
  it("accumulates deltas while streaming and finishes on done", () => {
    let state = summaryReducer(initialSummaryState, { type: "start" });
    state = summaryReducer(state, { type: "delta", text: "On " });
    state = summaryReducer(state, { type: "delta", text: "track." });
    state = summaryReducer(state, { type: "done" });
    expect(state).toEqual({ text: "On track.", status: "done", error: null });
  });

  it("ignores deltas that arrive when not streaming", () => {
    const state = summaryReducer(initialSummaryState, { type: "delta", text: "late" });
    expect(state.text).toBe("");
  });

  it("records errors and clears text on a new start", () => {
    let state = summaryReducer(initialSummaryState, { type: "start" });
    state = summaryReducer(state, { type: "error", message: "boom" });
    expect(state.status).toBe("error");
    expect(state.error).toBe("boom");
    state = summaryReducer(state, { type: "start" });
    expect(state).toEqual({ text: "", status: "streaming", error: null });
  });
});

describe("parseSseData", () => {
  it("reads well-formed delta payloads", () => {
    expect(parseSseData('{"text":"hi"}')).toEqual({ text: "hi" });
  });

  it("rejects malformed or unexpected payloads", () => {
    expect(parseSseData("not json")).toBeNull();
    expect(parseSseData('{"text": 3}')).toBeNull();
    expect(parseSseData("null")).toBeNull();
  });
});
