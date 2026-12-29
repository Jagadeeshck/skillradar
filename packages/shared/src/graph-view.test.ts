import { describe, expect, it } from "vitest";
import {
  GRAPH_PANEL,
  contrastRatio,
  expand,
  groupByFamily,
  jobGradient,
  labelPolicy,
  neighbourIds,
  panelNodeColour,
  sectorLayout,
  selectFocusView,
  showMore,
  topImportanceIds,
} from "./graph-view";
import type { GraphNode, SkillNetworkResponse } from "./types";

const FAMILIES = ["Backend Engineering", "Data Engineering", "Platform", "Security", "ML"];

/** 120 jobs, 40 skills (10 yours, 6 related, 24 missing), 5 clusters: the shape the API returns by default. */
export function fixtureNetwork(): SkillNetworkResponse {
  const nodes: GraphNode[] = [{ id: "user", type: "user", label: "You" }];
  const edges: SkillNetworkResponse["edges"] = [];
  for (let i = 0; i < 40; i += 1) {
    const status = i < 10 ? "strong" : i < 16 ? "partial" : "missing";
    nodes.push({ id: `skill:s${i}`, type: "skill", label: `Skill ${i}`, status, category: i % 2 ? "backend" : "data", jobs_unlocked: status === "missing" ? 40 - i : null, jobs_requiring: 5 });
    if (status !== "missing") edges.push({ source: "user", target: `skill:s${i}`, weight: status === "strong" ? 1 : 0.5 });
  }
  for (let j = 1; j <= 120; j += 1) {
    nodes.push({ id: `job:${j}`, type: "job", label: `Job ${j}`, job_id: j, title: `Job ${j}`, score: ((j * 37) % 100) / 100, role_family: FAMILIES[j % FAMILIES.length] });
    edges.push({ source: `skill:s${j % 40}`, target: `job:${j}`, weight: 0.3 });
    edges.push({ source: `skill:s${(j + 7) % 40}`, target: `job:${j}`, weight: 0.2 });
  }
  FAMILIES.forEach((family, i) => {
    nodes.push({ id: `cluster:${family}`, type: "cluster", label: family, count: 10 + i, avg_score: 0.4, role_family: family });
    edges.push({ source: "user", target: `cluster:${family}`, weight: 0.4 });
  });
  return { resume_profile_id: 1, nodes, edges, limit: 120, total_jobs: 120, shown_jobs: 120, clustered_jobs: 0 };
}

const net = fixtureNetwork();
const types = (nodes: GraphNode[], type: string) => nodes.filter((n) => n.type === type);

describe("selectFocusView", () => {
  it("shows a small focused subset: about 30 nodes out of 165", () => {
    const view = selectFocusView(net);
    expect(net.nodes).toHaveLength(166);
    expect(view.shown).toBe(30);
    expect(view.total).toBe(166);
    expect(types(view.network.nodes, "user")).toHaveLength(1);
    expect(types(view.network.nodes, "job")).toHaveLength(8);
    expect(types(view.network.nodes, "skill").filter((n) => n.status !== "missing")).toHaveLength(12);
    expect(types(view.network.nodes, "skill").filter((n) => n.status === "missing")).toHaveLength(9);
  });
  it("takes the best jobs, the strongest skills and the missing skills that unlock most", () => {
    const view = selectFocusView(net);
    const best = [...types(net.nodes, "job")].sort((a, b) => (b.score ?? 0) - (a.score ?? 0)).slice(0, 8).map((n) => n.id);
    expect(types(view.network.nodes, "job").map((n) => n.id).sort()).toEqual(best.sort());
    expect(types(view.network.nodes, "skill").filter((n) => n.status === "strong").map((n) => n.label)).toContain("Skill 0");
    expect(view.network.nodes.find((n) => n.id === "skill:s16")).toBeDefined();
    expect(view.network.nodes.find((n) => n.id === "skill:s39")).toBeUndefined();
  });
  it("only keeps edges between visible nodes", () => {
    const view = selectFocusView(net);
    const ids = new Set(view.ids);
    expect(view.network.edges.every((e) => ids.has(e.source) && ids.has(e.target))).toBe(true);
  });
  it("includes clusters when there is room and respects explicit caps", () => {
    const small = selectFocusView(net, { maxSkills: 3, maxMissing: 2, maxJobs: 2 });
    expect(types(small.network.nodes, "cluster")).toHaveLength(5);
    expect(small.shown).toBe(1 + 2 + 3 + 2 + 5);
    expect(selectFocusView(net, { maxNodes: 10 }).shown).toBe(10);
  });
  it("is deterministic and independent of node order", () => {
    const first = selectFocusView(net).ids;
    expect(selectFocusView({ ...net, nodes: [...net.nodes].reverse() }).ids.slice().sort()).toEqual(first.slice().sort());
  });
});

describe("expand and showMore", () => {
  it("expand adds the best neighbours of a node and nothing twice", () => {
    const view = selectFocusView(net);
    const next = expand(net, view.ids, "skill:s1");
    expect(next.shown).toBeGreaterThan(view.shown);
    expect(next.shown).toBeLessThanOrEqual(view.shown + 12);
    expect(new Set(next.ids).size).toBe(next.ids.length);
    const added = next.ids.filter((id) => !view.ids.includes(id));
    expect(added.every((id) => neighbourIds(net, "skill:s1").includes(id))).toBe(true);
    expect(expand(net, next.ids, "skill:s1", 0).shown).toBe(next.shown);
  });
  it("showMore adds 20 nodes at a time until everything is shown", () => {
    let view = selectFocusView(net);
    const before = view.shown;
    view = showMore(net, view.ids);
    expect(view.shown).toBe(before + 20);
    for (let i = 0; i < 20; i += 1) view = showMore(net, view.ids);
    expect(view.shown).toBe(net.nodes.length);
  });
});

describe("labelPolicy", () => {
  const top = topImportanceIds(net.nodes);
  const job = net.nodes.find((n) => n.id === "job:1")!;
  it("always labels you and labels selected, hovered and neighbours of the selection", () => {
    expect(labelPolicy(net.nodes[0]!, {})).toBe(true);
    expect(labelPolicy(job, {})).toBe(false);
    expect(labelPolicy(job, { selectedId: "job:1" })).toBe(true);
    expect(labelPolicy(job, { hoveredId: "job:1" })).toBe(true);
    expect(labelPolicy(job, { neighbours: new Set(["job:1"]) })).toBe(true);
    expect(labelPolicy(job, { topIds: top })).toBe(top.has("job:1"));
  });
  it("labels fewer than 20 nodes in the default view", () => {
    const view = selectFocusView(net);
    const topIds = topImportanceIds(view.network.nodes);
    expect(view.network.nodes.filter((n) => labelPolicy(n, { topIds })).length).toBeLessThan(20);
    const selected = "skill:s0";
    const neighbours = new Set(neighbourIds(view.network, selected));
    const labelled = view.network.nodes.filter((n) => labelPolicy(n, { selectedId: selected, neighbours, topIds }));
    expect(labelled.length).toBeLessThan(20);
  });
});

describe("sectorLayout", () => {
  const size = { width: 900, height: 600 };
  const view = selectFocusView(net, { maxNodes: 60, maxJobs: 30 });
  it("is deterministic, centres the user and positions every node inside the canvas", () => {
    const layout = sectorLayout(view.network, size);
    expect(sectorLayout({ nodes: [...view.network.nodes].reverse() }, size)).toEqual(layout);
    expect(layout.user).toEqual({ x: 450, y: 300 });
    expect(Object.keys(layout)).toHaveLength(view.network.nodes.length);
    for (const p of Object.values(layout)) {
      expect(p.x).toBeGreaterThanOrEqual(0);
      expect(p.x).toBeLessThanOrEqual(900);
      expect(p.y).toBeGreaterThanOrEqual(0);
      expect(p.y).toBeLessThanOrEqual(600);
    }
  });
  it("keeps every role family in its own angular sector", () => {
    const layout = sectorLayout(view.network, size);
    const angle = (id: string) => Math.atan2(layout[id]!.y - 300, layout[id]!.x - 450);
    const groups = groupByFamily(view.network.nodes);
    expect(groups.length).toBeGreaterThan(1);
    const ranges = groups.map((g) => {
      const angles = g.nodes.map((n) => (angle(n.id) + 2.5 * Math.PI) % (2 * Math.PI)).sort((a, b) => a - b);
      return [angles[0]!, angles[angles.length - 1]!] as const;
    });
    const sorted = [...ranges].sort((a, b) => a[0] - b[0]);
    for (let i = 1; i < sorted.length; i += 1) expect(sorted[i]![0]).toBeGreaterThan(sorted[i - 1]![1] - 1e-6);
  });
});

describe("groupByFamily", () => {
  it("groups jobs and clusters by role family, largest first and Other last", () => {
    const groups = groupByFamily([
      { id: "job:1", type: "job", label: "a", role_family: "B", score: 0.2 },
      { id: "job:2", type: "job", label: "b", role_family: "B", score: 0.9 },
      { id: "job:3", type: "job", label: "c", role_family: null, score: 0.5 },
      { id: "job:4", type: "job", label: "d", role_family: "A", score: 0.5 },
      { id: "skill:x", type: "skill", label: "x" },
    ]);
    expect(groups.map((g) => g.family)).toEqual(["B", "A", "Other"]);
    expect(groups[0]!.nodes.map((n) => n.id)).toEqual(["job:2", "job:1"]);
  });
});

describe("panel colours", () => {
  const colours = {
    label: GRAPH_PANEL.label,
    user: GRAPH_PANEL.user,
    strong: GRAPH_PANEL.strong,
    partial: GRAPH_PANEL.partial,
    missing: GRAPH_PANEL.missing,
    cluster: GRAPH_PANEL.cluster,
    jobLow: GRAPH_PANEL.jobLow,
    jobHigh: GRAPH_PANEL.jobHigh,
    jobMid: jobGradient(0.5),
    edgeActive: GRAPH_PANEL.edgeActive,
  };
  it("computes WCAG ratios", () => {
    expect(contrastRatio("#000000", "#ffffff")).toBe(21);
    expect(contrastRatio("#ffffff", "#ffffff")).toBe(1);
  });
  it.each(Object.entries(colours))("%s has at least 4.5:1 against both ends of the panel gradient", (_name, colour) => {
    expect(contrastRatio(colour, GRAPH_PANEL.from)).toBeGreaterThanOrEqual(4.5);
    expect(contrastRatio(colour, GRAPH_PANEL.to)).toBeGreaterThanOrEqual(4.5);
  });
  it("never uses near-black text on the dark panel and keeps the outline darker than the label", () => {
    expect(GRAPH_PANEL.label.toLowerCase()).not.toBe("#0f172a");
    expect(contrastRatio("#0f172a", GRAPH_PANEL.to)).toBeLessThan(4.5);
    expect(contrastRatio(GRAPH_PANEL.label, GRAPH_PANEL.outline)).toBeGreaterThanOrEqual(4.5);
  });
  it("maps nodes to the palette", () => {
    expect(panelNodeColour({ type: "skill", status: "strong" })).toBe(GRAPH_PANEL.strong);
    expect(panelNodeColour({ type: "skill", status: "partial" })).toBe(GRAPH_PANEL.partial);
    expect(panelNodeColour({ type: "skill", status: "missing" })).toBe(GRAPH_PANEL.missing);
    expect(panelNodeColour({ type: "job", score: 0 })).toBe(GRAPH_PANEL.jobLow);
    expect(panelNodeColour({ type: "job", score: 1 })).toBe(GRAPH_PANEL.jobHigh);
  });
});
