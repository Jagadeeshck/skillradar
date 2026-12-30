import { describe, expect, it } from "vitest";
import {
  CAREER_NODE_RADIUS,
  CAREER_PALETTE,
  EMPTY_SELECTION,
  careerNodeColour,
  choiceLevel,
  columnLayout,
  minimumSeparation,
  recentre,
  select,
  selectionFromResponse,
  selectionQuery,
} from "./career-graph";
import { GRAPH_PANEL, contrastRatio } from "./graph-view";
import type { CareerGraphNode } from "./types";

const node = (id: string, kind: CareerGraphNode["kind"], fit: number | null = null, open_jobs: number | null = null): CareerGraphNode => ({ id, kind, label: id, fit, open_jobs, tier: null, flags: [], href: null, detail: null, why: null, missing: [] });
const SIZE = { width: 1000, height: 600 };
const full = (): CareerGraphNode[] => [
  node("profile", "profile"),
  node("r", "role", 80),
  ...Array.from({ length: 6 }, (_, i) => node(`l${i}`, "location", null, 10 - i)),
  ...Array.from({ length: 8 }, (_, i) => node(`c${i}`, "company", 90 - i * 5)),
  ...Array.from({ length: 10 }, (_, i) => node(`j${i}`, "job", 95 - i * 3)),
];
const entries = (m: Map<string, unknown>) => [...m.entries()].sort(([a], [b]) => (a < b ? -1 : 1));

describe("columnLayout", () => {
  it("is deterministic, whatever the input order", () => {
    const nodes = full();
    const a = columnLayout(nodes, SIZE);
    const b = columnLayout([...nodes].reverse(), SIZE);
    expect(entries(a)).toEqual(entries(b));
    expect(entries(columnLayout(nodes, SIZE))).toEqual(entries(a));
  });
  it("puts each kind in its own column, left to right", () => {
    const positions = columnLayout(full(), SIZE);
    const xs = ["profile", "r", "l0", "c0", "j0"].map((id) => positions.get(id)!.x);
    expect([...xs].sort((p, q) => p - q)).toEqual(xs);
    expect(new Set(xs).size).toBe(5);
  });
  it("does not overlap nodes and stays inside the canvas", () => {
    const positions = columnLayout(full(), SIZE);
    expect(minimumSeparation(positions)).toBeGreaterThan(2 * CAREER_NODE_RADIUS);
    for (const p of positions.values()) {
      expect(p.x).toBeGreaterThanOrEqual(CAREER_NODE_RADIUS);
      expect(p.x).toBeLessThanOrEqual(SIZE.width - CAREER_NODE_RADIUS);
      expect(p.y).toBeGreaterThanOrEqual(CAREER_NODE_RADIUS);
      expect(p.y).toBeLessThanOrEqual(SIZE.height - CAREER_NODE_RADIUS);
    }
  });
  it("puts the best fit nearest the middle of its column", () => {
    const positions = columnLayout(full(), SIZE);
    const distance = (id: string) => Math.abs(positions.get(id)!.y - SIZE.height / 2);
    expect(distance("j0")).toBeLessThanOrEqual(distance("j1"));
    expect(distance("j1")).toBeLessThanOrEqual(distance("j9"));
  });
  it("handles an empty graph and a single node", () => {
    expect(columnLayout([], SIZE).size).toBe(0);
    expect(columnLayout([node("profile", "profile")], SIZE).get("profile")!.y).toBe(SIZE.height / 2);
  });
});

describe("colours", () => {
  it("pass 4.5:1 on both ends of the panel gradient", () => {
    const colours = [...Object.values(CAREER_PALETTE), careerNodeColour({ kind: "job", fit: 0 }), careerNodeColour({ kind: "job", fit: 100 }), careerNodeColour({ kind: "job", fit: null })];
    for (const colour of colours) {
      expect(contrastRatio(colour, GRAPH_PANEL.from)).toBeGreaterThanOrEqual(4.5);
      expect(contrastRatio(colour, GRAPH_PANEL.to)).toBeGreaterThanOrEqual(4.5);
    }
  });
});

describe("selection", () => {
  const all = { role: "search-engineer", location: "city:london", companyId: 7 };
  it("re-centring drops every later selection", () => {
    expect(recentre(all, "role")).toEqual({ role: "search-engineer", location: null, companyId: null });
    expect(recentre(all, "location")).toEqual({ role: "search-engineer", location: "city:london", companyId: null });
    expect(recentre(all, "company")).toEqual(all);
    expect(recentre(all, "profile")).toEqual(EMPTY_SELECTION);
  });
  it("choosing a new role clears location and company, choosing a location clears the company", () => {
    expect(select(all, "role", "siem-engineer")).toEqual({ role: "siem-engineer", location: null, companyId: null });
    expect(select(all, "location", "remote")).toEqual({ role: "search-engineer", location: "remote", companyId: null });
    expect(select({ ...all, companyId: null }, "company", "9")).toEqual({ ...all, companyId: 9 });
  });
  it("builds a query with only consistent parts", () => {
    expect(selectionQuery(EMPTY_SELECTION)).toEqual({});
    expect(selectionQuery(all)).toEqual({ role: "search-engineer", location: "city:london", company_id: 7 });
    expect(selectionQuery({ role: null, location: "remote", companyId: 3 })).toEqual({});
  });
  it("reads the selection back from a breadcrumb and names the level a click chooses", () => {
    const breadcrumb = [
      { level: "profile" as const, id: null, label: "Profile" },
      { level: "role" as const, id: "search-engineer", label: "Search engineer" },
      { level: "location" as const, id: "remote", label: "Remote" },
      { level: "company" as const, id: "7", label: "Acme" },
    ];
    expect(selectionFromResponse({ breadcrumb })).toEqual({ role: "search-engineer", location: "remote", companyId: 7 });
    expect(selectionFromResponse({ breadcrumb: breadcrumb.slice(0, 1) })).toEqual(EMPTY_SELECTION);
    expect(choiceLevel({ level: "job" })).toBeNull();
    expect(choiceLevel({ level: "company" })).toBe("company");
  });
});
