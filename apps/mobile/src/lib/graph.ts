import {
  GRAPH_PANEL,
  fractionToPercent,
  applyClientFilters,
  edgeColour,
  edgeWidth,
  labelPolicy,
  nodeColour,
  panelNodeColour,
  sectorLayout,
  selectFocusView,
  topImportanceIds,
  type GraphLayout,
  type GraphNode,
  type SkillNetworkResponse,
} from "@skillradar/shared";
/** The mobile canvas shows at most this many nodes, chosen by selectFocusView. The full list sits below the canvas. */
export const MOBILE_NODE_LIMIT = 30;
/** Labels on the canvas: you, the selected node and the best few. */
export const MOBILE_LABELS = 5;
export type MobileGraph = { network: SkillNetworkResponse; layout: GraphLayout; total: number };
export function prepareMobileGraph(network: SkillNetworkResponse, size: number): MobileGraph {
  const view = selectFocusView(network, { maxNodes: MOBILE_NODE_LIMIT, maxJobs: 6, maxSkills: 8, maxMissing: 6 });
  return { network: view.network, layout: sectorLayout(view.network, { width: size, height: size }), total: view.total };
}
/** Ids that get a text label on the canvas. */
export function labelledIds(nodes: GraphNode[], selectedId: string | null): Set<string> {
  const topIds = topImportanceIds(nodes, MOBILE_LABELS);
  return new Set(nodes.filter((n) => labelPolicy(n, { selectedId, topIds })).map((n) => n.id));
}

export function visibleNodes(network: SkillNetworkResponse, minScore?: number): GraphNode[] {
  return minScore === undefined ? network.nodes : applyClientFilters(network, { min_score: minScore }).nodes;
}

/** Nodes for the plain list below the canvas: jobs by score, then skills by status. Skips the user and clusters. */
export function listNodes(network: SkillNetworkResponse): { jobs: GraphNode[]; skills: GraphNode[] } {
  const jobs = network.nodes.filter((n) => n.type === "job").sort((a, b) => (b.score ?? 0) - (a.score ?? 0));
  const order: Record<string, number> = { strong: 0, partial: 1, missing: 2 };
  const skills = network.nodes
    .filter((n) => n.type === "skill")
    .sort((a, b) => (order[a.status ?? "missing"] ?? 3) - (order[b.status ?? "missing"] ?? 3) || (a.label < b.label ? -1 : 1));
  return { jobs, skills };
}

/** Lines for the bottom panel, the same facts as the web detail panel. */
export function nodeDetailLines(node: GraphNode): string[] {
  if (node.type === "job") {
    const lines = [node.company ?? "Unknown company", `Match ${fractionToPercent(node.score)}%`];
    if (node.work_mode) lines.push(`Work mode: ${node.work_mode}`);
    if (node.country_code) lines.push(`Country: ${node.country_code}`);
    if (node.salary_min != null || node.salary_max != null) {
      const range = [node.salary_min, node.salary_max].filter((v) => v != null).map((v) => Math.round(Number(v)).toLocaleString("en-GB"));
      lines.push(`Salary: ${range.join(" to ")} ${node.currency ?? ""}`.trim());
    }
    return lines;
  }
  if (node.type === "skill") {
    const lines = [`Status: ${node.status ?? "missing"}`];
    if (node.category) lines.push(`Category: ${node.category}`);
    if (node.jobs_requiring != null) lines.push(`Needed by ${node.jobs_requiring} jobs`);
    if (node.status === "missing" && node.jobs_unlocked != null) lines.push(`Unlocks ${node.jobs_unlocked} jobs at 70% or more`);
    return lines;
  }
  if (node.type === "cluster") return [`${node.count ?? 0} more jobs`, `Average match ${fractionToPercent(node.avg_score)}%`];
  return ["You"];
}

export { GRAPH_PANEL, edgeColour, edgeWidth, nodeColour, panelNodeColour };
