import type { Point } from "./fanCurve";

// Outside React, so it survives closing the panel and changing tabs.
let draft: Point[] | null = null;

export const loadDraft = () => draft;
export const storeDraft = (next: Point[] | null) => {
  draft = next;
};
