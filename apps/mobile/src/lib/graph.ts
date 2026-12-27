import {
  applyClientFilters,
  capAndCluster,
  edgeColour,
  edgeWidth,
  nodeColour,
  radialLayout,
  type GraphLayout,
  type GraphNode,
  type SkillNetworkResponse,
} from "@skillradar/shared";

/** The mobile canvas shows at most this many job nodes; the rest are folded into clusters. */
export const MOBILE_JOB_LIMIT = 25;

export type MobileGraph = { network: SkillNetworkResponse; layout: GraphLayout };

export function prepareMobileGraph(network: SkillNetworkResponse, size: number): MobileGraph {
  const capped = capAndCluster(network, MOBILE_JOB_LIMIT);
  return { network: capped, layout: radialLayout(capped, { width: size, height: size }) };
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
    const lines = [node.company ?? "Unknown company", `Match ${Math.round((node.score ?? 0) * 100)}%`];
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
  if (node.type === "cluster") return [`${node.count ?? 0} more jobs`, `Average match ${Math.round((node.avg_score ?? 0) * 100)}%`];
  return ["You"];
}

export { edgeColour, edgeWidth, nodeColour };
