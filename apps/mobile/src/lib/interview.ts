import type { ChecklistItem } from "@skillradar/shared";

export function checklistProgress(items: Pick<ChecklistItem, "done">[]): { done: number; total: number; percent: number } {
  const total = items.length;
  const done = items.filter((item) => item.done).length;
  return { done, total, percent: total ? Math.round((done / total) * 100) : 0 };
}

/** Returns a new list with one item toggled. */
export function toggleItem<T extends Pick<ChecklistItem, "key" | "done">>(items: T[], key: string): T[] {
  return items.map((item) => (item.key === key ? { ...item, done: !item.done } : item));
}

/** The practice score is a keyword and structure score, not a judgement of correctness. */
export function practiceScoreLabel(score: number): string {
  return `${Math.round(score)}/100 keyword and structure score`;
}

export function canSubmitAnswer(answer: string, busy: boolean): boolean {
  return !busy && answer.trim().length > 0;
}
