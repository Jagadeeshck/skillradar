import type { CompanyGraphCity } from "@skillradar/shared";
import { cityKey } from "@/lib/companies";

type CityCompany = CompanyGraphCity["companies"][number];

/** At this zoom and above, a city opens into one badge per company. Below it, nearby cities cluster. */
export const COMPANY_ZOOM = 8;
export const CLUSTER_PIXELS = 64;
export const BIG_BADGES = 3;
export const BADGE = 34;
export const BIG_BADGE = 52;
export const OPEN_STYLE_URL = "https://tiles.openfreemap.org/styles/dark";
export const MAP_ATTRIBUTION = "© OpenFreeMap © OpenMapTiles © OpenStreetMap contributors";

export type Point = { x: number; y: number };
export type Project = (lon: number, lat: number) => Point;

export type CityMarker = {
  kind: "cluster";
  id: string;
  x: number;
  y: number;
  /** Largest city in the cluster. */
  city: CompanyGraphCity;
  cityCount: number;
  roles: number;
  /** The company with the most roles in the largest city; its logo fronts the bubble. */
  lead: CityCompany | null;
};
export type CompanyMarker = {
  kind: "company";
  id: string;
  x: number;
  y: number;
  company: CityCompany;
  city: CompanyGraphCity;
  big: boolean;
  /** Callout text for the top hirers, e.g. "Mistral AI · 29 roles". */
  pill: string | null;
};
export type MapMarker = CityMarker | CompanyMarker;

export function rolesLabel(count: number): string {
  return `${count} ${count === 1 ? "role" : "roles"}`;
}

export function pillText(company: CityCompany): string {
  return `${company.name} · ${rolesLabel(company.open_jobs)}`;
}

/** Companies in a city, busiest first (the API already sorts them; this keeps the layout stable if it did not). */
function ranked(city: CompanyGraphCity): CityCompany[] {
  return [...city.companies].sort((a, b) => b.open_jobs - a.open_jobs || a.name.localeCompare(b.name));
}

/** Offsets on concentric rings so company badges around one city centre do not overlap. */
export function ringOffsets(count: number, big: number): Point[] {
  const offsets: Point[] = [];
  let ring = 0;
  let placed = 0;
  while (placed < count) {
    const radius = 46 + ring * 44 + (ring === 0 && big > 0 ? 14 : 0);
    const capacity = Math.max(1, Math.floor((2 * Math.PI * radius) / 62));
    const inRing = Math.min(capacity, count - placed);
    for (let i = 0; i < inRing; i += 1) {
      const angle = -Math.PI / 2 + (2 * Math.PI * i) / inRing + (ring % 2 ? Math.PI / capacity : 0);
      offsets.push({ x: radius * Math.cos(angle), y: radius * Math.sin(angle) });
    }
    placed += inRing;
    ring += 1;
  }
  return offsets;
}

/**
 * Turns cities into screen markers for one zoom level. Zoomed out, cities within CLUSTER_PIXELS of a larger city join
 * its cluster. Zoomed in (COMPANY_ZOOM and above), every city opens into its company badges.
 */
export function layoutMarkers(cities: CompanyGraphCity[], zoom: number, project: Project): MapMarker[] {
  const placed = [...cities]
    .sort((a, b) => b.open_jobs - a.open_jobs || a.city.localeCompare(b.city))
    .map((city) => ({ city, point: project(city.lon, city.lat) }));
  if (zoom >= COMPANY_ZOOM) {
    return placed.flatMap(({ city, point }) => {
      const companies = ranked(city);
      const offsets = ringOffsets(companies.length, Math.min(BIG_BADGES, companies.length));
      return companies.map((company, index): CompanyMarker => {
        const big = index < BIG_BADGES;
        return { kind: "company", id: `${cityKey(city)}:${company.id}`, x: point.x + offsets[index].x, y: point.y + offsets[index].y, company, city, big, pill: big ? pillText(company) : null };
      });
    });
  }
  const clusters: { lead: (typeof placed)[number]; members: CompanyGraphCity[]; point: Point }[] = [];
  for (const entry of placed) {
    const home = clusters.find((cluster) => Math.hypot(cluster.point.x - entry.point.x, cluster.point.y - entry.point.y) < CLUSTER_PIXELS);
    if (home) home.members.push(entry.city);
    else clusters.push({ lead: entry, members: [entry.city], point: entry.point });
  }
  return clusters.map((cluster): CityMarker => ({
    kind: "cluster",
    id: cityKey(cluster.lead.city),
    x: cluster.point.x,
    y: cluster.point.y,
    city: cluster.lead.city,
    cityCount: cluster.members.length,
    roles: cluster.members.reduce((sum, city) => sum + city.open_jobs, 0),
    lead: ranked(cluster.lead.city)[0] ?? null,
  }));
}

export type RegionSummary = {
  title: string;
  subtitle: string | null;
  companies: number;
  roles: number;
  /** Plain-language comparison with another city, from our own data only. Null when there is nothing to compare. */
  comparison: string | null;
};

function ratio(a: number, b: number): string {
  const value = b > 0 ? a / b : 0;
  return value >= 10 ? String(Math.round(value)) : (Math.round(value * 10) / 10).toString();
}

/** Header card numbers: the selected city, or all cities when none is selected (totalCompanies is the distinct company count from the graph). */
export function summarise(cities: CompanyGraphCity[], selected: string | null, totalCompanies?: number): RegionSummary {
  const byRoles = [...cities].sort((a, b) => b.open_jobs - a.open_jobs || a.city.localeCompare(b.city));
  const chosen = selected ? cities.find((city) => cityKey(city) === selected) : undefined;
  const companyCount = (city: CompanyGraphCity) => city.company_count ?? city.companies.length;
  if (chosen) {
    const other = byRoles.find((city) => cityKey(city) !== selected);
    return {
      title: chosen.city,
      subtitle: chosen.country_code,
      companies: companyCount(chosen),
      roles: chosen.open_jobs,
      comparison: other && other.open_jobs > 0 && chosen.open_jobs > 0 ? `${ratio(chosen.open_jobs, other.open_jobs)}× the roles of ${other.city}` : null,
    };
  }
  const top = byRoles[0];
  const second = byRoles[1];
  const listed = new Set(cities.flatMap((city) => city.companies.map((company) => company.id))).size;
  return {
    title: "All cities",
    subtitle: `${cities.length} ${cities.length === 1 ? "city" : "cities"}`,
    companies: totalCompanies ?? Math.max(listed, ...cities.map(companyCount)),
    roles: cities.reduce((sum, city) => sum + city.open_jobs, 0),
    comparison: top && second && second.open_jobs > 0 ? `${top.city} has ${ratio(top.open_jobs, second.open_jobs)}× the roles of ${second.city}` : null,
  };
}

/** Whether this browser can create a WebGL context; the Companies page falls back to the SVG map when it cannot. */
export function webglSupported(): boolean {
  try {
    const canvas = document.createElement("canvas");
    return Boolean(canvas.getContext("webgl2") ?? canvas.getContext("webgl"));
  } catch {
    return false;
  }
}
