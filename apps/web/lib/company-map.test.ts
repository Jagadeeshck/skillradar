import type { CompanyGraphCity } from "@skillradar/shared";
import { describe, expect, it } from "vitest";
import { BIG_BADGES, COMPANY_ZOOM, MAP_ATTRIBUTION, layoutMarkers, pillText, ringOffsets, summarise } from "@/lib/company-map";

function city(name: string, lon: number, lat: number, companies: [number, string, number][]): CompanyGraphCity {
  return {
    city: name,
    country_code: "GB",
    lat,
    lon,
    open_jobs: companies.reduce((sum, c) => sum + c[2], 0),
    company_count: companies.length,
    companies: companies.map(([id, label, open_jobs]) => ({ id, name: label, logo_url: null, open_jobs })),
  };
}

// Web mercator at 512 px tiles, the same maths MapLibre uses, so the test does not need a WebGL map.
const project = (zoom: number) => (lon: number, lat: number) => {
  const scale = 512 * 2 ** zoom;
  const sin = Math.sin((lat * Math.PI) / 180);
  return { x: ((lon + 180) / 360) * scale, y: (0.5 - Math.log((1 + sin) / (1 - sin)) / (4 * Math.PI)) * scale };
};

const london = city("London", -0.12, 51.5, [[1, "Alpha", 20], [2, "Beta", 9], [3, "Gamma", 7], [4, "Delta", 5], [5, "Epsilon", 2]]);
const cambridge = city("Cambridge", 0.12, 52.2, [[6, "Zeta", 3]]);
const berlin = city("Berlin", 13.4, 52.5, [[7, "Eta", 10]]);

describe("layoutMarkers", () => {
  it("clusters nearby cities when zoomed out and keeps distant cities apart", () => {
    const markers = layoutMarkers([london, cambridge, berlin], 4, project(4));
    expect(markers.every((m) => m.kind === "cluster")).toBe(true);
    const london_cluster = markers.find((m) => m.kind === "cluster" && m.city.city === "London");
    expect(london_cluster).toMatchObject({ cityCount: 2, roles: 46 });
    expect(markers).toHaveLength(2);
  });
  it("separates the same cities when zoomed in", () => {
    const markers = layoutMarkers([london, cambridge, berlin], COMPANY_ZOOM + 1, project(COMPANY_ZOOM + 1));
    expect(markers.every((m) => m.kind === "company")).toBe(true);
    expect(markers).toHaveLength(7);
  });
  it("makes the top hirers bigger with a callout pill, and the rest plain", () => {
    const markers = layoutMarkers([london], COMPANY_ZOOM, project(COMPANY_ZOOM));
    const big = markers.filter((m) => m.kind === "company" && m.big);
    expect(big).toHaveLength(BIG_BADGES);
    expect(big.map((m) => m.kind === "company" && m.pill)).toEqual(["Alpha · 20 roles", "Beta · 9 roles", "Gamma · 7 roles"]);
    expect(markers.filter((m) => m.kind === "company" && !m.big).every((m) => m.kind === "company" && m.pill === null)).toBe(true);
  });
  it("never stacks two company badges on the same spot", () => {
    const markers = layoutMarkers([london], COMPANY_ZOOM, project(COMPANY_ZOOM));
    const keys = new Set(markers.map((m) => `${Math.round(m.x)}:${Math.round(m.y)}`));
    expect(keys.size).toBe(markers.length);
  });
});

describe("ringOffsets", () => {
  it("returns one distinct offset per company, on growing rings", () => {
    const offsets = ringOffsets(14, 3);
    expect(offsets).toHaveLength(14);
    expect(new Set(offsets.map((o) => `${o.x.toFixed(1)}:${o.y.toFixed(1)}`)).size).toBe(14);
  });
});

describe("summarise", () => {
  it("compares the selected city with the next busiest one using only our own numbers", () => {
    const summary = summarise([london, cambridge, berlin], "GB:London");
    expect(summary).toMatchObject({ title: "London", companies: 5, roles: 43 });
    expect(summary.comparison).toBe("4.3× the roles of Berlin");
  });
  it("describes all cities when none is selected and has no comparison for a single city", () => {
    expect(summarise([london, berlin], null, 12)).toMatchObject({ title: "All cities", companies: 12, roles: 53, comparison: "London has 4.3× the roles of Berlin" });
    expect(summarise([london], "GB:London").comparison).toBeNull();
  });
});

describe("labels", () => {
  it("formats the callout and carries the required attribution", () => {
    expect(pillText({ id: 1, name: "Mistral AI", logo_url: null, open_jobs: 29 })).toBe("Mistral AI · 29 roles");
    expect(pillText({ id: 1, name: "Solo", logo_url: null, open_jobs: 1 })).toBe("Solo · 1 role");
    expect(MAP_ATTRIBUTION).toContain("OpenFreeMap");
    expect(MAP_ATTRIBUTION).toContain("OpenMapTiles");
    expect(MAP_ATTRIBUTION).toContain("OpenStreetMap");
  });
});
