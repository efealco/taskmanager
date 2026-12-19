export interface SummaryState {
  text: string;
  status: "idle" | "streaming" | "done" | "error";
  error: string | null;
}

export type SummaryAction =
  | { type: "start" }
  | { type: "delta"; text: string }
  | { type: "done" }
  | { type: "error"; message: string };

export const initialSummaryState: SummaryState = { text: "", status: "idle", error: null };

export function summaryReducer(state: SummaryState, action: SummaryAction): SummaryState {
  switch (action.type) {
    case "start":
      return { text: "", status: "streaming", error: null };
    case "delta":
      return state.status === "streaming" ? { ...state, text: state.text + action.text } : state;
    case "done":
      return { ...state, status: "done" };
    case "error":
      return { ...state, status: "error", error: action.message };
  }
}

/** Parse one SSE data payload. Returns null when the payload is not the shape the server sends. */
export function parseSseData(raw: string): { text: string } | null {
  try {
    const value: unknown = JSON.parse(raw);
    if (typeof value === "object" && value !== null && "text" in value && typeof value.text === "string") {
      return { text: value.text };
    }
    return null;
  } catch {
    return null;
  }
}
