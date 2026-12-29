/** Pure view model for the skill graph: a small focused subset, expansion, label policy, sector layout and colours. No DOM, no randomness. */
import type { GraphEdge, GraphNode, SkillNetworkResponse } from "./types";
import type { GraphLayout, LayoutSize, Point } from "./graph";

export type FocusOptions = {
  /** Strong and related skills, strongest edge first. */
  maxSkills?: number;
  /** Missing skills, most jobs unlocked first. */
  maxMissing?: number;
  /** Jobs, best score first. */
  maxJobs?: number;
  /** Hard cap on the nodes of the default view. Lowest priority nodes are dropped first. */
  maxNodes?: number;
};
export type FocusView = { network: SkillNetworkResponse; ids: string[]; shown: number; total: number };
export type LabelState = {
  selectedId?: string | null;
  hoveredId?: string | null;
  /** Ids adjacent to the selected node. */
  neighbours?: ReadonlySet<string>;
  /** Ids that always get a label, see topImportanceIds. */
  topIds?: ReadonlySet<string>;
};
export type FamilyGroup = { family: string; nodes: GraphNode[] };

export const DEFAULT_FOCUS = { maxSkills: 12, maxMissing: 10, maxJobs: 8, maxNodes: 30 } as const;
export const SHOW_MORE_STEP = 20;
export const EXPAND_LIMIT = 12;
export const TOP_LABELS = 8;
const OTHER = "Other";
const START_ANGLE = -Math.PI / 2;

const round2 = (value: number): number => Math.round(value * 100) / 100;
const clamp01 = (value: number): number => (Number.isFinite(value) ? Math.min(1, Math.max(0, value)) : 0);
const byText = (a: string, b: string): number => (a < b ? -1 : a > b ? 1 : 0);

/** Higher means more worth showing. Jobs by score, skills by status and jobs unlocked, clusters last. */
export function importance(node: GraphNode): number {
  if (node.type === "user") return 10;
  if (node.type === "job") return clamp01(node.score ?? 0);
  if (node.type === "skill") {
    if (node.status === "strong") return 0.9;
    if (node.status === "partial") return 0.7;
    return Math.min(0.89, 0.5 + 0.04 * (node.jobs_unlocked ?? 0));
  }
  return 0.3;
}
const byImportance = (a: GraphNode, b: GraphNode): number => importance(b) - importance(a) || byText(a.id, b.id);

function userEdgeWeights(network: SkillNetworkResponse): Map<string, number> {
  const weights = new Map<string, number>();
  for (const edge of network.edges) if (edge.source === "user") weights.set(edge.target, edge.weight);
  return weights;
}

/** Sub network holding only `ids` (in network order) and the edges between them. */
export function subNetwork(network: SkillNetworkResponse, ids: Iterable<string>): SkillNetworkResponse {
  const keep = new Set(ids);
  const nodes = network.nodes.filter((n) => keep.has(n.id));
  const kept = new Set(nodes.map((n) => n.id));
  const edges = network.edges.filter((e) => kept.has(e.source) && kept.has(e.target));
  return { ...network, nodes, edges };
}

/**
 * The default view: you, up to 12 strongest skills by edge weight, up to 10 missing skills by jobs unlocked,
 * up to 8 top scoring jobs and the role family clusters that still fit under `maxNodes` (30).
 */
export function selectFocusView(network: SkillNetworkResponse, options: FocusOptions = {}): FocusView {
  const { maxSkills, maxMissing, maxJobs, maxNodes } = { ...DEFAULT_FOCUS, ...options };
  const weights = userEdgeWeights(network);
  const weight = (n: GraphNode): number => weights.get(n.id) ?? (n.status === "strong" ? 1 : n.status === "partial" ? 0.5 : 0);
  const skills = network.nodes.filter((n) => n.type === "skill");
  const have = skills.filter((n) => n.status !== "missing").sort((a, b) => weight(b) - weight(a) || byText(a.label, b.label) || byText(a.id, b.id));
  const missing = skills.filter((n) => n.status === "missing").sort((a, b) => (b.jobs_unlocked ?? 0) - (a.jobs_unlocked ?? 0) || byText(a.label, b.label) || byText(a.id, b.id));
  const jobs = network.nodes.filter((n) => n.type === "job").sort(byImportance);
  const clusters = network.nodes.filter((n) => n.type === "cluster").sort((a, b) => (b.count ?? 0) - (a.count ?? 0) || byText(a.id, b.id));
  const user = network.nodes.filter((n) => n.type === "user");
  // Priority order when the cap bites: user, jobs, skills you have, missing skills, clusters.
  const ordered = [...user, ...jobs.slice(0, maxJobs), ...have.slice(0, maxSkills), ...missing.slice(0, maxMissing), ...clusters].slice(0, Math.max(0, maxNodes));
  return viewOf(network, ordered.map((n) => n.id));
}

function viewOf(network: SkillNetworkResponse, ids: string[]): FocusView {
  const unique = [...new Set(ids)];
  const sub = subNetwork(network, unique);
  return { network: sub, ids: sub.nodes.map((n) => n.id), shown: sub.nodes.length, total: network.nodes.length };
}

/** Ids adjacent to `nodeId` in the full network. */
export function neighbourIds(network: Pick<SkillNetworkResponse, "edges">, nodeId: string): string[] {
  const out = new Set<string>();
  for (const e of network.edges as GraphEdge[]) {
    if (e.source === nodeId) out.add(e.target);
    else if (e.target === nodeId) out.add(e.source);
  }
  return [...out].sort(byText);
}

/** Adds up to `limit` of the most important neighbours of `nodeId` to the visible ids. */
export function expand(network: SkillNetworkResponse, visible: readonly string[], nodeId: string, limit: number = EXPAND_LIMIT): FocusView {
  const byId = new Map(network.nodes.map((n) => [n.id, n]));
  const seen = new Set(visible);
  const add = neighbourIds(network, nodeId)
    .map((id) => byId.get(id))
    .filter((n): n is GraphNode => n !== undefined && !seen.has(n.id))
    .sort(byImportance)
    .slice(0, Math.max(0, limit));
  const base = seen.has(nodeId) || !byId.has(nodeId) ? [] : [nodeId];
  return viewOf(network, [...visible, ...base, ...add.map((n) => n.id)]);
}

/** Adds the next `step` (20) most important hidden nodes. */
export function showMore(network: SkillNetworkResponse, visible: readonly string[], step: number = SHOW_MORE_STEP): FocusView {
  const seen = new Set(visible);
  const add = network.nodes.filter((n) => !seen.has(n.id)).sort(byImportance).slice(0, Math.max(0, step));
  return viewOf(network, [...visible, ...add.map((n) => n.id)]);
}

/** Makes sure `nodeId` is visible, pulling in its best neighbours so it is not floating alone. */
export function reveal(network: SkillNetworkResponse, visible: readonly string[], nodeId: string): FocusView {
  return expand(network, visible, nodeId, 4);
}

/** The `count` most important node ids (the user is always among them). */
export function topImportanceIds(nodes: readonly GraphNode[], count: number = TOP_LABELS): Set<string> {
  return new Set([...nodes].sort(byImportance).slice(0, Math.max(0, count)).map((n) => n.id));
}

/** True when the node gets a text label: you, the selected and hovered node, neighbours of the selection, and the top-N. */
export function labelPolicy(node: Pick<GraphNode, "id" | "type">, state: LabelState): boolean {
  if (node.type === "user") return true;
  if (state.selectedId === node.id || state.hoveredId === node.id) return true;
  if (state.neighbours?.has(node.id)) return true;
  return state.topIds?.has(node.id) ?? false;
}

/** Job and cluster nodes grouped by role family, largest family first, "Other" last. */
export function groupByFamily(nodes: readonly GraphNode[]): FamilyGroup[] {
  const groups = new Map<string, GraphNode[]>();
  for (const node of nodes) {
    if (node.type !== "job" && node.type !== "cluster") continue;
    const family = node.role_family ?? OTHER;
    groups.set(family, [...(groups.get(family) ?? []), node]);
  }
  return [...groups.entries()]
    .map(([family, list]) => ({ family, nodes: list.sort(byImportance) }))
    .sort((a, b) => Number(a.family === OTHER) - Number(b.family === OTHER) || b.nodes.length - a.nodes.length || byText(a.family, b.family));
}

function polar(angle: number, radius: number, cx: number, cy: number): Point {
  return { x: round2(cx + radius * Math.cos(angle)), y: round2(cy + radius * Math.sin(angle)) };
}

/**
 * User at the centre. Skills on an inner band sorted by category, then status. Jobs in one angular sector per role
 * family (sector width follows the family size), better scores nearer the centre. Clusters sit on the outer edge in
 * their family's sector. Deterministic and independent of node order.
 */
export function sectorLayout(network: Pick<SkillNetworkResponse, "nodes">, { width, height }: LayoutSize): GraphLayout {
  const cx = width / 2;
  const cy = height / 2;
  const radius = Math.min(width, height) / 2;
  const layout: GraphLayout = {};
  const status: Record<string, number> = { strong: 0, partial: 1, missing: 2 };
  for (const node of network.nodes) if (node.type === "user") layout[node.id] = { x: cx, y: cy };
  const skills = network.nodes
    .filter((n) => n.type === "skill")
    .sort((a, b) => byText(a.category ?? "", b.category ?? "") || (status[a.status ?? "missing"] ?? 3) - (status[b.status ?? "missing"] ?? 3) || byText(a.label, b.label) || byText(a.id, b.id));
  skills.forEach((node, i) => {
    const band = i % 2 === 0 ? 0.3 : 0.4;
    layout[node.id] = polar(START_ANGLE + (2 * Math.PI * i) / Math.max(skills.length, 1), radius * band, cx, cy);
  });
  const groups = groupByFamily(network.nodes);
  const total = groups.reduce((n, g) => n + g.nodes.length, 0) || 1;
  let start = START_ANGLE;
  for (const group of groups) {
    const span = (2 * Math.PI * group.nodes.length) / total;
    const jobs = group.nodes.filter((n) => n.type === "job");
    const clusters = group.nodes.filter((n) => n.type === "cluster");
    jobs.forEach((node, i) => {
      const angle = start + (span * (i + 0.5)) / jobs.length;
      const r = radius * (0.6 + 0.25 * (1 - clamp01(node.score ?? 0)) + (i % 2 === 0 ? 0 : 0.08));
      layout[node.id] = polar(angle, r, cx, cy);
    });
    clusters.forEach((node, i) => {
      layout[node.id] = polar(start + (span * (i + 0.5)) / clusters.length, radius * 0.97, cx, cy);
    });
    start += span;
  }
  return layout;
}

/** Colours for the dark graph panel. Every colour passes 4.5:1 against both ends of the panel gradient. */
export const GRAPH_PANEL = {
  from: "#020617",
  to: "#1e1b4b",
  label: "#e2e8f0",
  outline: "#0f172a",
  outlineOpacity: 0.85,
  user: "#f8fafc",
  strong: "#34d399",
  partial: "#fbbf24",
  missing: "#fb7185",
  cluster: "#94a3b8",
  jobLow: "#818cf8",
  jobHigh: "#22d3ee",
  edge: "#94a3b8",
  edgeActive: "#e2e8f0",
  selected: "#f8fafc",
} as const;

function channels(hex: string): [number, number, number] {
  const value = hex.replace("#", "");
  return [0, 2, 4].map((i) => parseInt(value.slice(i, i + 2), 16)) as [number, number, number];
}
function luminance(hex: string): number {
  const [r, g, b] = channels(hex).map((c) => {
    const s = c / 255;
    return s <= 0.03928 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4;
  }) as [number, number, number];
  return 0.2126 * r + 0.7152 * g + 0.0722 * b;
}
/** WCAG 2.x contrast ratio between two #rrggbb colours, 1 to 21. */
export function contrastRatio(a: string, b: string): number {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x) as [number, number];
  return round2((hi + 0.05) / (lo + 0.05));
}
/** Job colour from indigo (low score) to cyan (high score). */
export function jobGradient(score: number | null | undefined): string {
  const t = clamp01(score ?? 0);
  const low = channels(GRAPH_PANEL.jobLow);
  const high = channels(GRAPH_PANEL.jobHigh);
  return `#${low.map((c, i) => Math.round(c + (high[i]! - c) * t).toString(16).padStart(2, "0")).join("")}`;
}
/** Node fill on the dark panel: strong emerald, partial amber, missing rose, jobs indigo to cyan by score. */
export function panelNodeColour(node: Pick<GraphNode, "type" | "status" | "score">): string {
  if (node.type === "user") return GRAPH_PANEL.user;
  if (node.type === "cluster") return GRAPH_PANEL.cluster;
  if (node.type === "skill") return node.status === "strong" ? GRAPH_PANEL.strong : node.status === "partial" ? GRAPH_PANEL.partial : GRAPH_PANEL.missing;
  return jobGradient(node.score);
}
