/** Pure helpers for the skill network graph: deterministic layout, capping and filtering. No randomness, no DOM. */
import type { GraphEdge, GraphNode, SkillNetworkResponse } from "./types";

export type Point = { x: number; y: number };
export type LayoutSize = { width: number; height: number };
export type GraphLayout = Record<string, Point>;
/** Client-side filters over the job nodes already loaded. Names match the API query. */
export type ClientGraphFilters = {
  country?: string;
  work_mode?: string;
  min_salary?: number;
  min_score?: number;
  role_family?: string;
};

export const MAX_CLUSTERS = 8;
const OTHER = "Other";
const GOLDEN_ANGLE = Math.PI * (3 - Math.sqrt(5));
const START_ANGLE = -Math.PI / 2;
const STATUS_ORDER: Record<string, number> = { strong: 0, partial: 1, missing: 2 };

const clamp01 = (value: number): number => (Number.isFinite(value) ? Math.min(1, Math.max(0, value)) : 0);
const round2 = (value: number): number => Math.round(value * 100) / 100;
const byText = (a: string, b: string): number => (a < b ? -1 : a > b ? 1 : 0);

/** Highest score first, then newest job id first (same tie-break as the API). */
function byScoreDesc(a: GraphNode, b: GraphNode): number {
  return (b.score ?? 0) - (a.score ?? 0) || (b.job_id ?? 0) - (a.job_id ?? 0) || byText(a.id, b.id);
}

function onRing(index: number, count: number, radius: number, cx: number, cy: number): Point {
  const angle = START_ANGLE + (2 * Math.PI * index) / Math.max(count, 1);
  return { x: round2(cx + radius * Math.cos(angle)), y: round2(cy + radius * Math.sin(angle)) };
}

/**
 * User at the centre. Skills on an inner ring grouped strong, partial, missing. Jobs between 45% and 95% of the
 * radius, closer to the centre the higher the score (radius grows as 1 - score). Clusters on the outer ring.
 */
export function radialLayout(network: Pick<SkillNetworkResponse, "nodes">, { width, height }: LayoutSize): GraphLayout {
  const cx = width / 2;
  const cy = height / 2;
  const radius = Math.min(width, height) / 2;
  const layout: GraphLayout = {};
  const skills = network.nodes
    .filter((n) => n.type === "skill")
    .sort((a, b) => (STATUS_ORDER[a.status ?? "missing"] ?? 3) - (STATUS_ORDER[b.status ?? "missing"] ?? 3) || byText(a.label, b.label) || byText(a.id, b.id));
  const jobs = network.nodes.filter((n) => n.type === "job").sort(byScoreDesc);
  const clusters = network.nodes.filter((n) => n.type === "cluster").sort((a, b) => byText(a.label, b.label) || byText(a.id, b.id));
  for (const node of network.nodes) if (node.type === "user") layout[node.id] = { x: cx, y: cy };
  skills.forEach((node, i) => (layout[node.id] = onRing(i, skills.length, radius * 0.28, cx, cy)));
  jobs.forEach((node, i) => {
    const r = radius * (0.45 + 0.5 * (1 - clamp01(node.score ?? 0)));
    const angle = START_ANGLE + i * GOLDEN_ANGLE;
    layout[node.id] = { x: round2(cx + r * Math.cos(angle)), y: round2(cy + r * Math.sin(angle)) };
  });
  clusters.forEach((node, i) => (layout[node.id] = onRing(i, clusters.length, radius, cx, cy)));
  return layout;
}

function dropJobEdges(edges: GraphEdge[], kept: Set<string>): GraphEdge[] {
  return edges.filter((e) => kept.has(e.source) && kept.has(e.target));
}

/**
 * Keeps the best `max` job nodes and folds the rest into at most MAX_CLUSTERS role-family clusters,
 * merged with clusters already present. Returns a new network.
 */
export function capAndCluster(network: SkillNetworkResponse, max: number): SkillNetworkResponse {
  const limit = Math.max(0, Math.floor(max));
  const jobs = network.nodes.filter((n) => n.type === "job").sort(byScoreDesc);
  const shown = jobs.slice(0, limit);
  const dropped = jobs.slice(limit);
  const groups = new Map<string, { count: number; sum: number }>();
  const add = (family: string, count: number, sum: number) => {
    const group = groups.get(family) ?? { count: 0, sum: 0 };
    groups.set(family, { count: group.count + count, sum: group.sum + sum });
  };
  for (const node of network.nodes) {
    if (node.type === "cluster") add(node.role_family ?? OTHER, node.count ?? 0, (node.avg_score ?? 0) * (node.count ?? 0));
  }
  for (const node of dropped) add(node.role_family ?? OTHER, 1, node.score ?? 0);
  const named = [...groups.entries()].filter(([family]) => family !== OTHER).sort((a, b) => b[1].count - a[1].count || byText(a[0], b[0]));
  const final = new Map(named.slice(0, MAX_CLUSTERS - 1));
  const leftovers = [...named.slice(MAX_CLUSTERS - 1).map(([, g]) => g), ...(groups.has(OTHER) ? [groups.get(OTHER)!] : [])];
  if (leftovers.length) final.set(OTHER, { count: leftovers.reduce((n, g) => n + g.count, 0), sum: leftovers.reduce((n, g) => n + g.sum, 0) });
  const clusters: GraphNode[] = [...final.entries()]
    .sort((a, b) => Number(a[0] === OTHER) - Number(b[0] === OTHER) || b[1].count - a[1].count || byText(a[0], b[0]))
    .map(([family, g]) => {
      const avg = g.count ? Math.round((g.sum / g.count) * 10000) / 10000 : 0;
      return { id: `cluster:${family}`, type: "cluster", label: family, score: avg, count: g.count, avg_score: avg, role_family: family === OTHER ? null : family };
    });
  const nodes = [...network.nodes.filter((n) => n.type === "user" || n.type === "skill"), ...shown, ...clusters];
  const ids = new Set(nodes.map((n) => n.id));
  const edges = dropJobEdges(network.edges.filter((e) => !e.target.startsWith("cluster:")), ids);
  for (const c of clusters) edges.push({ source: "user", target: c.id, weight: c.avg_score ?? 0 });
  const clustered = clusters.reduce((n, c) => n + (c.count ?? 0), 0);
  return { ...network, nodes, edges, limit, shown_jobs: shown.length, clustered_jobs: clustered };
}

/** Hides job nodes that fail the filters. Skills, clusters and the user stay. Returns a new network. */
export function applyClientFilters(network: SkillNetworkResponse, filters: ClientGraphFilters): SkillNetworkResponse {
  const wanted = (node: GraphNode): boolean => {
    if (node.type !== "job") return true;
    if (filters.country && node.country_code?.toUpperCase() !== filters.country.toUpperCase()) return false;
    if (filters.work_mode && node.work_mode !== filters.work_mode) return false;
    if (filters.role_family && node.role_family !== filters.role_family) return false;
    if (filters.min_score !== undefined && (node.score ?? 0) < filters.min_score) return false;
    if (filters.min_salary !== undefined) {
      const top = node.salary_max ?? node.salary_min;
      if (top === null || top === undefined || top < filters.min_salary) return false;
    }
    return true;
  };
  const nodes = network.nodes.filter(wanted);
  const ids = new Set(nodes.map((n) => n.id));
  const shown = nodes.filter((n) => n.type === "job").length;
  return { ...network, nodes, edges: dropJobEdges(network.edges, ids), shown_jobs: shown };
}

/** Line width in pixels for an edge weight between 0 and 1. */
export function edgeWidth(weight: number): number {
  return round2(1 + 5 * clamp01(weight));
}

/** Slate for weak edges up to sky for strong ones. */
export function edgeColour(weight: number): string {
  const w = clamp01(weight);
  return w >= 0.5 ? "#0284c7" : w >= 0.25 ? "#64748b" : "#cbd5e1";
}

/** Skill status colours: strong green, partial amber, missing red. Other nodes use the brand-neutral colours. */
export function nodeColour(node: Pick<GraphNode, "type" | "status" | "score">): string {
  if (node.type === "user") return "#0f172a";
  if (node.type === "cluster") return "#94a3b8";
  if (node.type === "skill") return node.status === "strong" ? "#16a34a" : node.status === "partial" ? "#d97706" : "#dc2626";
  const score = clamp01(node.score ?? 0);
  return score >= 0.8 ? "#0284c7" : score >= 0.6 ? "#38bdf8" : "#7dd3fc";
}
