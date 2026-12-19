import { describe, expect, it } from "vitest";
import type { DraftTask } from "../api/types";
import { selectDrafts } from "./drafts";

const draft = (title: string, depends_on: number[] = []): DraftTask => ({
  title,
  description: "",
  priority: "medium",
  estimate_hours: 1,
  depends_on,
});

describe("selectDrafts", () => {
  it("keeps everything when all drafts are selected", () => {
    const drafts = [draft("a"), draft("b", [0])];
    expect(selectDrafts(drafts, [true, true])).toEqual(drafts);
  });

  it("renumbers dependencies after an earlier draft is removed", () => {
    const drafts = [draft("a"), draft("b"), draft("c", [0, 1])];
    const result = selectDrafts(drafts, [false, true, true]);
    expect(result.map((d) => d.title)).toEqual(["b", "c"]);
    // "c" depended on a (removed) and b (now at position 0).
    expect(result[1]?.depends_on).toEqual([0]);
  });

  it("maps dependencies that survive onto their new positions", () => {
    const drafts = [draft("a"), draft("b"), draft("c", [1])];
    const result = selectDrafts(drafts, [true, false, true]);
    expect(result[1]?.depends_on).toEqual([]);
    const kept = selectDrafts([draft("a"), draft("b", [0]), draft("c", [1])], [true, true, false]);
    expect(kept.map((d) => d.depends_on)).toEqual([[], [0]]);
  });

  it("returns an empty list when nothing is selected", () => {
    expect(selectDrafts([draft("a")], [false])).toEqual([]);
  });
});
