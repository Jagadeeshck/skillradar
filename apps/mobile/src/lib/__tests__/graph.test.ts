import type { GraphNode, SkillNetworkResponse } from "@skillradar/shared";
import { labelledIds, listNodes, MOBILE_NODE_LIMIT, nodeDetailLines, prepareMobileGraph } from "../graph";

function network(jobCount: number): SkillNetworkResponse {
  const nodes: GraphNode[] = [{ id: "user", type: "user", label: "You" }];
  nodes.push({ id: "skill:python", type: "skill", label: "Python", status: "strong" });
  nodes.push({ id: "skill:rust", type: "skill", label: "Rust", status: "missing", jobs_unlocked: 3 });
  for (let i = 1; i <= jobCount; i += 1) {
    nodes.push({ id: `job:${i}`, type: "job", label: `Job ${i}`, job_id: i, score: i / 100, role_family: i % 2 ? "Data" : "Backend" });
  }
  return { resume_profile_id: 1, nodes, edges: [], limit: 300, total_jobs: jobCount, shown_jobs: jobCount, clustered_jobs: 0 };
}

describe("mobile graph", () => {
  it("focuses the canvas on at most 30 nodes and labels at most 5 plus the selection", () => {
    const { network: focused, layout, total } = prepareMobileGraph(network(60), 320);
    expect(MOBILE_NODE_LIMIT).toBe(30);
    expect(total).toBe(63);
    expect(focused.nodes.length).toBeLessThanOrEqual(30);
    expect(focused.nodes.filter((n) => n.type === "job")).toHaveLength(6);
    expect(focused.nodes.filter((n) => n.type === "job").every((n) => (n.score ?? 0) >= 0.55)).toBe(true);
    expect(layout.user).toEqual({ x: 160, y: 160 });
    expect(Object.keys(layout)).toHaveLength(focused.nodes.length);
    const plain = labelledIds(focused.nodes, null);
    expect(plain.size).toBeLessThanOrEqual(6);
    expect(plain.has("user")).toBe(true);
    expect(labelledIds(focused.nodes, "skill:rust").has("skill:rust")).toBe(true);
  });
  it("keeps all jobs when there are fewer than the cap", () => {
    expect(prepareMobileGraph(network(5), 300).network.nodes.filter((n) => n.type === "job")).toHaveLength(5);
  });
  it("lists jobs by score and skills by status", () => {
    const { jobs, skills } = listNodes(network(3));
    expect(jobs.map((j) => j.job_id)).toEqual([3, 2, 1]);
    expect(skills.map((s) => s.label)).toEqual(["Python", "Rust"]);
  });

  it("describes nodes for the bottom panel", () => {
    expect(nodeDetailLines({ id: "job:1", type: "job", label: "J", company: "Acme", score: 0.826, work_mode: "remote", salary_min: 50000, salary_max: 60000, currency: "GBP" })).toEqual([
      "Acme",
      "Match 83%",
      "Work mode: remote",
      "Salary: 50,000 to 60,000 GBP",
    ]);
    expect(nodeDetailLines({ id: "skill:rust", type: "skill", label: "Rust", status: "missing", jobs_requiring: 9, jobs_unlocked: 3 })).toEqual([
      "Status: missing",
      "Needed by 9 jobs",
      "Unlocks 3 jobs at 70% or more",
    ]);
  });
});
