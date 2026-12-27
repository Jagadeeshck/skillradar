import { describe, expect, it } from "vitest";
import { applyClientFilters, capAndCluster, edgeColour, edgeWidth, nodeColour, radialLayout } from "./graph";
import type { GraphNode, SkillNetworkResponse } from "./types";

function job(id: number, score: number, extra: Partial<GraphNode> = {}): GraphNode {
  return { id: `job:${id}`, type: "job", label: `Job ${id}`, job_id: id, title: `Job ${id}`, score, role_family: "Backend Engineering", ...extra };
}

function network(jobs: GraphNode[], clusters: GraphNode[] = []): SkillNetworkResponse {
  const nodes: GraphNode[] = [
    { id: "user", type: "user", label: "You" },
    { id: "skill:python", type: "skill", label: "Python", status: "strong" },
    { id: "skill:kafka", type: "skill", label: "Kafka", status: "missing" },
    { id: "skill:go", type: "skill", label: "Go", status: "partial" },
    ...jobs,
    ...clusters,
  ];
  const edges = [
    { source: "user", target: "skill:python", weight: 1 },
    ...jobs.map((j) => ({ source: "skill:python", target: j.id, weight: 0.5 })),
    ...clusters.map((c) => ({ source: "user", target: c.id, weight: c.avg_score ?? 0 })),
  ];
  return { resume_profile_id: 1, nodes, edges, limit: 120, total_jobs: jobs.length, shown_jobs: jobs.length, clustered_jobs: 0 };
}

const size = { width: 800, height: 600 };
const dist = (p: { x: number; y: number }) => Math.hypot(p.x - 400, p.y - 300);

describe("radialLayout", () => {
  const jobs = [job(1, 0.9), job(2, 0.5), job(3, 0.7), job(4, 0.5, { job_id: 9 })];
  const net = network(jobs, [{ id: "cluster:Data", type: "cluster", label: "Data", count: 5, avg_score: 0.4, role_family: "Data" }]);

  it("is deterministic and independent of node order", () => {
    const first = radialLayout(net, size);
    expect(radialLayout(net, size)).toEqual(first);
    expect(radialLayout({ nodes: [...net.nodes].reverse() }, size)).toEqual(first);
  });

  it("puts the user at the centre and gives every node a position inside the canvas", () => {
    const layout = radialLayout(net, size);
    expect(layout.user).toEqual({ x: 400, y: 300 });
    expect(Object.keys(layout).sort()).toEqual(net.nodes.map((n) => n.id).sort());
    for (const p of Object.values(layout)) {
      expect(p.x).toBeGreaterThanOrEqual(100 - 1e-9);
      expect(p.x).toBeLessThanOrEqual(700 + 1e-9);
      expect(p.y).toBeGreaterThanOrEqual(-1e-9);
      expect(p.y).toBeLessThanOrEqual(600 + 1e-9);
    }
  });

  it("places higher scoring jobs closer to the centre and equal scores at equal distance", () => {
    const layout = radialLayout(net, size);
    expect(dist(layout["job:1"])).toBeLessThan(dist(layout["job:3"]));
    expect(dist(layout["job:3"])).toBeLessThan(dist(layout["job:2"]));
    expect(dist(layout["job:2"])).toBeCloseTo(dist(layout["job:4"]), 1);
    expect(layout["job:2"]).not.toEqual(layout["job:4"]);
  });

  it("keeps skills on an inner ring grouped strong, partial, missing, and clusters outermost", () => {
    const layout = radialLayout(net, size);
    const ring = ["skill:python", "skill:go", "skill:kafka"].map((id) => dist(layout[id]));
    ring.forEach((d) => expect(d).toBeCloseTo(300 * 0.28, 1));
    // Strong starts at the top of the ring, then partial, then missing, going clockwise.
    expect(layout["skill:python"].y).toBeLessThan(layout["skill:go"].y);
    expect(Math.max(...jobs.map((j) => dist(layout[j.id])))).toBeLessThan(dist(layout["cluster:Data"]));
    expect(Math.min(...jobs.map((j) => dist(layout[j.id])))).toBeGreaterThan(ring[0]);
  });
});

describe("capAndCluster", () => {
  const families = ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J"];
  const many = Array.from({ length: 40 }, (_, i) => job(i + 1, 1 - i / 100, { role_family: i % 5 === 0 ? null : families[i % 10] }));

  it("keeps the best jobs and summarises the rest in at most 8 clusters", () => {
    const capped = capAndCluster(network(many), 10);
    const kept = capped.nodes.filter((n) => n.type === "job");
    const clusters = capped.nodes.filter((n) => n.type === "cluster");
    expect(kept.map((n) => n.job_id)).toEqual([1, 2, 3, 4, 5, 6, 7, 8, 9, 10]);
    expect(clusters.length).toBeGreaterThan(0);
    expect(clusters.length).toBeLessThanOrEqual(8);
    expect(clusters.reduce((n, c) => n + (c.count ?? 0), 0)).toBe(30);
    expect(capped.shown_jobs).toBe(10);
    expect(capped.clustered_jobs).toBe(30);
    expect(capped.limit).toBe(10);
    expect(kept.length + clusters.length).toBeLessThanOrEqual(10 + 8);
  });

  it("averages cluster scores, labels the catch-all Other with no role family, and drops edges of removed jobs", () => {
    const capped = capAndCluster(network([job(1, 0.9), job(2, 0.6, { role_family: null }), job(3, 0.4, { role_family: null })]), 1);
    const other = capped.nodes.find((n) => n.id === "cluster:Other");
    expect(other).toMatchObject({ label: "Other", role_family: null, count: 2, avg_score: 0.5 });
    const ids = new Set(capped.nodes.map((n) => n.id));
    expect(capped.edges.every((e) => ids.has(e.source) && ids.has(e.target))).toBe(true);
    expect(capped.edges.filter((e) => e.target === "cluster:Other")).toEqual([{ source: "user", target: "cluster:Other", weight: 0.5 }]);
  });

  it("merges into existing clusters and never exceeds the cluster limit", () => {
    const existing = families.slice(0, 8).map((f, i) => ({ id: `cluster:${f}`, type: "cluster" as const, label: f, count: 10 - i, avg_score: 0.5, role_family: f }));
    const capped = capAndCluster(network([job(1, 0.9, { role_family: "A" }), job(2, 0.8, { role_family: "A" })], existing), 1);
    const clusters = capped.nodes.filter((n) => n.type === "cluster");
    expect(clusters.length).toBeLessThanOrEqual(8);
    expect(clusters.reduce((n, c) => n + (c.count ?? 0), 0)).toBe(existing.reduce((n, c) => n + (c.count ?? 0), 0) + 1);
    expect(clusters.find((c) => c.id === "cluster:A")?.count).toBe(11);
  });

  it("does not change the input and returns everything when under the cap", () => {
    const net = network([job(1, 0.9), job(2, 0.8)]);
    const before = JSON.stringify(net);
    const same = capAndCluster(net, 5);
    expect(JSON.stringify(net)).toBe(before);
    expect(same.nodes.filter((n) => n.type === "cluster")).toEqual([]);
    expect(same.nodes).toHaveLength(net.nodes.length);
  });
});

describe("applyClientFilters", () => {
  const net = network([
    job(1, 0.9, { country_code: "GB", work_mode: "remote", salary_min: 50000, salary_max: 70000 }),
    job(2, 0.5, { country_code: "DE", work_mode: "hybrid", salary_min: 90000, salary_max: null }),
    job(3, 0.8, { country_code: "GB", work_mode: "onsite", role_family: "Data" }),
  ]);
  const titles = (filters: Parameters<typeof applyClientFilters>[1]) =>
    applyClientFilters(net, filters).nodes.filter((n) => n.type === "job").map((n) => n.job_id);

  it("filters job nodes only", () => {
    expect(titles({})).toEqual([1, 2, 3]);
    expect(titles({ country: "gb" })).toEqual([1, 3]);
    expect(titles({ work_mode: "hybrid" })).toEqual([2]);
    expect(titles({ min_score: 0.8 })).toEqual([1, 3]);
    expect(titles({ role_family: "Data" })).toEqual([3]);
    expect(titles({ min_salary: 80000 })).toEqual([2]);
    expect(titles({ min_salary: 60000 })).toEqual([1, 2]);
    const filtered = applyClientFilters(net, { country: "DE" });
    expect(filtered.nodes.filter((n) => n.type === "skill")).toHaveLength(3);
    expect(filtered.shown_jobs).toBe(1);
    expect(filtered.edges.some((e) => e.target === "job:1")).toBe(false);
  });
});

describe("style helpers", () => {
  it("scales edge width and colour with weight and clamps out-of-range values", () => {
    expect(edgeWidth(0)).toBe(1);
    expect(edgeWidth(1)).toBe(6);
    expect(edgeWidth(5)).toBe(6);
    expect(edgeWidth(-1)).toBe(1);
    expect(edgeWidth(Number.NaN)).toBe(1);
    expect(edgeColour(0.1)).not.toBe(edgeColour(0.9));
  });

  it("colours skills by status", () => {
    const colours = (["strong", "partial", "missing"] as const).map((status) => nodeColour({ type: "skill", status, score: null }));
    expect(new Set(colours).size).toBe(3);
  });
});
