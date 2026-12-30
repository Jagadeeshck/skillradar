/** Pure view model for the career graph: deterministic left to right column layout, selection helpers and colours. No DOM, no randomness. */
import type { CareerGraphNode, CareerGraphQuery, CareerGraphResponse } from "./types";
import { GRAPH_PANEL, jobGradient } from "./graph-view";
export type CareerKind = CareerGraphNode["kind"];
export type CareerPoint = { x: number; y: number; column: number };
export type CareerLayoutSize = { width: number; height: number; padding?: number };
/** Left to right: profile, role, location, company, job. */
export const CAREER_COLUMNS: readonly CareerKind[] = ["profile", "role", "location", "company", "job"];
export const CAREER_NODE_RADIUS = 22;
/** Fill colours on the dark panel. Each passes 4.5:1 against both panel gradient ends (see the test). */
export const CAREER_PALETTE = {
  profile: GRAPH_PANEL.user,
  role: "#818cf8",
  location: "#22d3ee",
  company: "#34d399",
} as const;
const byText = (a: string, b: string): number => (a < b ? -1 : a > b ? 1 : 0);
const bestFirst = (a: CareerGraphNode, b: CareerGraphNode): number => (b.fit ?? -1) - (a.fit ?? -1) || (b.open_jobs ?? 0) - (a.open_jobs ?? 0) || byText(a.id, b.id);
/** Slot indexes ordered from the middle outwards: 3 slots give 1, 0, 2. */
function middleOut(count: number): number[] {
  const mid = Math.floor((count - 1) / 2);
  const order = count > 0 ? [mid] : [];
  for (let d = 1; order.length < count; d++) {
    if (mid - d >= 0) order.push(mid - d);
    if (mid + d < count) order.push(mid + d);
  }
  return order;
}
/**
 * Positions for every node. Columns are spaced evenly across the width, the nodes of a column evenly down the height,
 * best fit nearest the middle. The same input always gives the same output.
 */
export function columnLayout(nodes: readonly CareerGraphNode[], size: CareerLayoutSize): Map<string, CareerPoint> {
  const padding = size.padding ?? CAREER_NODE_RADIUS * 2;
  const columnGap = (size.width - 2 * padding) / (CAREER_COLUMNS.length - 1);
  const positions = new Map<string, CareerPoint>();
  CAREER_COLUMNS.forEach((kind, column) => {
    const members = nodes.filter((n) => n.kind === kind).sort(bestFirst);
    if (members.length === 0) return;
    const gap = (size.height - 2 * padding) / members.length;
    const slots = middleOut(members.length);
    members.forEach((node, rank) => {
      positions.set(node.id, { x: padding + column * columnGap, y: padding + gap * (slots[rank]! + 0.5), column });
    });
  });
  return positions;
}
/** Smallest distance between two node centres; above 2 * CAREER_NODE_RADIUS means no node overlaps. */
export function minimumSeparation(positions: ReadonlyMap<string, CareerPoint>): number {
  const points = [...positions.values()];
  let best = Infinity;
  for (let i = 0; i < points.length; i++) {
    for (let j = i + 1; j < points.length; j++) best = Math.min(best, Math.hypot(points[i]!.x - points[j]!.x, points[i]!.y - points[j]!.y));
  }
  return best;
}
export function careerNodeColour(node: Pick<CareerGraphNode, "kind" | "fit">): string {
  return node.kind === "job" ? jobGradient((node.fit ?? 0) / 100) : CAREER_PALETTE[node.kind];
}
export type CareerSelection = { role: string | null; location: string | null; companyId: number | null };
export const EMPTY_SELECTION: CareerSelection = { role: null, location: null, companyId: null };
export type SelectableLevel = "role" | "location" | "company";
/** Choosing a node at a level keeps the earlier choices and drops every later one. */
export function select(current: CareerSelection, level: SelectableLevel, id: string | number): CareerSelection {
  if (level === "role") return { role: String(id), location: null, companyId: null };
  if (level === "location") return { role: current.role, location: String(id), companyId: null };
  return { ...current, companyId: Number(id) };
}
/** Clicking a breadcrumb or the role selector re-centres on that level: later selections are dropped. "profile" clears everything. */
export function recentre(current: CareerSelection, level: "profile" | SelectableLevel): CareerSelection {
  if (level === "profile") return EMPTY_SELECTION;
  if (level === "role") return { role: current.role, location: null, companyId: null };
  if (level === "location") return { role: current.role, location: current.location, companyId: null };
  return current;
}
export function selectionQuery(selection: CareerSelection): CareerGraphQuery {
  return {
    ...(selection.role ? { role: selection.role } : {}),
    ...(selection.role && selection.location ? { location: selection.location } : {}),
    ...(selection.role && selection.location && selection.companyId != null ? { company_id: selection.companyId } : {}),
  };
}
/** The selection a response was built for, read from its breadcrumb. */
export function selectionFromResponse(response: Pick<CareerGraphResponse, "breadcrumb">): CareerSelection {
  const find = (level: string) => response.breadcrumb.find((c) => c.level === level)?.id ?? null;
  const company = find("company");
  return { role: find("role"), location: find("location"), companyId: company == null ? null : Number(company) };
}
/** Level a click on a row of this response chooses; jobs are leaves that open their own page. */
export function choiceLevel(response: Pick<CareerGraphResponse, "level">): SelectableLevel | null {
  return response.level === "job" ? null : response.level;
}
