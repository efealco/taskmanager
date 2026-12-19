import type { DraftTask } from "../api/types";

/**
 * Keep only the selected drafts and renumber their dependencies.
 * A dependency on an unselected draft is dropped, because it no longer exists in the batch.
 */
export function selectDrafts(drafts: DraftTask[], included: boolean[]): DraftTask[] {
  const newIndex = new Map<number, number>();
  let next = 0;
  drafts.forEach((_, index) => {
    if (included[index]) newIndex.set(index, next++);
  });
  return drafts
    .filter((_, index) => included[index])
    .map((draft) => ({
      ...draft,
      depends_on: draft.depends_on.flatMap((dep) => {
        const mapped = newIndex.get(dep);
        return mapped === undefined ? [] : [mapped];
      }),
    }));
}
