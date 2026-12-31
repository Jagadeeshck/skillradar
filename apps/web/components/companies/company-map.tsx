"use client";
import { canvas, type CompanyGraphCity } from "@skillradar/shared";
import { geoMercator, geoPath } from "d3-geo";
import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { feature } from "topojson-client";
import { LogoBadge } from "@/components/companies/logo-badge";
import { cityColour, cityKey, cityRadius } from "@/lib/companies";
const WIDTH = 900;
const HEIGHT = 560;
const LABELLED_CITIES = 8;
const LIST_CAP = 50;
type Transform = { k: number; x: number; y: number };
const IDENTITY: Transform = { k: 1, x: 0, y: 0 };
// The map is fitted to the UK and western/central Europe; cities outside the box are clipped.
const FIT_BOX = { type: "MultiPoint" as const, coordinates: [[-11, 36], [30, 36], [30, 61], [-11, 61]] };
type Topology = Parameters<typeof feature>[0];
type CountryCollection = { type: "FeatureCollection"; features: { type: "Feature"; geometry: never; properties: { name?: string } }[] };
export default function CompanyMap({ cities, unmappedJobs }: { cities: CompanyGraphCity[]; unmappedJobs: number }) {
  const [countries, setCountries] = useState<CountryCollection | null>(null);
  const [failed, setFailed] = useState(false);
  const [transform, setTransform] = useState<Transform>(IDENTITY);
  const [hovered, setHovered] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>(null);
  const [showAll, setShowAll] = useState(false);
  const svg = useRef<SVGSVGElement>(null);
  const drag = useRef<{ x: number; y: number; moved: boolean } | null>(null);
  useEffect(() => {
    let alive = true;
    fetch("/maps/europe.topo.json")
      .then((response) => (response.ok ? response.json() : Promise.reject(new Error("map data missing"))))
      .then((topology: Topology) => {
        if (alive) setCountries(feature(topology, (topology as unknown as { objects: { countries: never } }).objects.countries) as unknown as CountryCollection);
      })
      .catch(() => alive && setFailed(true));
    return () => {
      alive = false;
    };
  }, []);
  const projection = useMemo(() => geoMercator().fitExtent([[8, 8], [WIDTH - 8, HEIGHT - 8]], FIT_BOX), []);
  const path = useMemo(() => geoPath(projection), [projection]);
  const maxJobs = Math.max(1, ...cities.map((city) => city.open_jobs));
  const placed = useMemo(
    () =>
      cities
        .map((city) => ({ city, point: projection([city.lon, city.lat]) }))
        .filter((entry): entry is { city: CompanyGraphCity; point: [number, number] } => entry.point !== null)
        // Largest first in the array, drawn last so small cities stay clickable on top.
        .sort((a, b) => b.city.open_jobs - a.city.open_jobs),
    [cities, projection],
  );
  const labelled = new Set(placed.slice(0, LABELLED_CITIES).map((entry) => cityKey(entry.city)));
  const active = cities.find((city) => cityKey(city) === (hovered ?? selected)) ?? null;
  const chosen = cities.find((city) => cityKey(city) === selected) ?? null;
  useEffect(() => {
    // React registers wheel listeners as passive, so zoom-by-wheel is attached natively to be able to stop page scroll.
    const element = svg.current;
    if (!element) return;
    function onWheel(event: WheelEvent) {
      event.preventDefault();
      const factor = event.deltaY < 0 ? 1.15 : 1 / 1.15;
      const box = element!.getBoundingClientRect();
      const px = ((event.clientX - box.left) / box.width) * WIDTH;
      const py = ((event.clientY - box.top) / box.height) * HEIGHT;
      setTransform((t) => zoomAt(t, factor, px, py));
    }
    element.addEventListener("wheel", onWheel, { passive: false });
    return () => element.removeEventListener("wheel", onWheel);
  }, []);
  function onPointerDown(event: React.PointerEvent<SVGSVGElement>) {
    drag.current = { x: event.clientX, y: event.clientY, moved: false };
  }
  function onPointerMove(event: React.PointerEvent<SVGSVGElement>) {
    const state = drag.current;
    if (!state || event.buttons === 0) return;
    const box = event.currentTarget.getBoundingClientRect();
    const dx = ((event.clientX - state.x) / box.width) * WIDTH;
    const dy = ((event.clientY - state.y) / box.height) * HEIGHT;
    if (Math.abs(dx) + Math.abs(dy) > 2) state.moved = true;
    state.x = event.clientX;
    state.y = event.clientY;
    setTransform((t) => clampTransform({ ...t, x: t.x + dx, y: t.y + dy }));
  }
  function choose(key: string) {
    if (drag.current?.moved) return;
    setSelected((current) => (current === key ? null : key));
    setShowAll(false);
  }
  const listed = chosen ? (showAll ? chosen.companies : chosen.companies.slice(0, LIST_CAP)) : [];
  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_300px]">
      <div className="relative overflow-hidden rounded-xl border border-slate-800" style={{ background: canvas.ocean }}>
        <svg
          ref={svg}
          viewBox={`0 0 ${WIDTH} ${HEIGHT}`}
          role="group"
          aria-label="Map of open jobs by city. The same cities are listed in the table below."
          className="h-auto w-full touch-none select-none"
          onPointerDown={onPointerDown}
          onPointerMove={onPointerMove}
          onPointerUp={() => setTimeout(() => (drag.current = null), 0)}
          onPointerLeave={() => (drag.current = null)}
        >
          <defs>
            <clipPath id="company-map-clip">
              <rect width={WIDTH} height={HEIGHT} />
            </clipPath>
          </defs>
          <rect width={WIDTH} height={HEIGHT} fill={canvas.ocean} />
          <g clipPath="url(#company-map-clip)">
            <g transform={`translate(${transform.x} ${transform.y}) scale(${transform.k})`}>
              {countries?.features.map((country, index) => (
                <path key={country.properties.name ?? index} d={path(country as never) ?? undefined} fill={canvas.land} stroke={canvas.border} strokeWidth={0.6 / transform.k} />
              ))}
              {placed.map(({ city, point }) => {
                const key = cityKey(city);
                const radius = cityRadius(city.open_jobs, maxJobs) / Math.sqrt(transform.k);
                const isSelected = key === selected;
                return (
                  <g key={key}>
                    <circle
                      cx={point[0]}
                      cy={point[1]}
                      r={radius}
                      fill={cityColour(city.open_jobs, maxJobs)}
                      fillOpacity={0.8}
                      stroke={isSelected ? canvas.selected : canvas.ocean}
                      strokeWidth={(isSelected ? 2.5 : 1) / transform.k}
                      tabIndex={0}
                      role="button"
                      aria-pressed={isSelected}
                      aria-label={`${city.city}, ${city.country_code}: ${city.open_jobs} open jobs at ${city.companies.length} companies`}
                      className="cursor-pointer outline-none focus-visible:stroke-white"
                      onPointerEnter={() => setHovered(key)}
                      onPointerLeave={() => setHovered(null)}
                      onFocus={() => setHovered(key)}
                      onBlur={() => setHovered(null)}
                      onClick={() => choose(key)}
                      onKeyDown={(event) => {
                        if (event.key === "Enter" || event.key === " ") {
                          event.preventDefault();
                          choose(key);
                        }
                      }}
                    />
                    {labelled.has(key) || key === hovered || isSelected ? (
                      <text
                        x={point[0]}
                        y={point[1] - radius - 3}
                        textAnchor="middle"
                        fontSize={12 / transform.k}
                        fontWeight={600}
                        fill={canvas.label}
                        stroke={canvas.labelHalo}
                        strokeWidth={3 / transform.k}
                        paintOrder="stroke"
                        pointerEvents="none"
                      >
                        {city.city}
                      </text>
                    ) : null}
                  </g>
                );
              })}
            </g>
          </g>
        </svg>
        <div className="absolute right-3 top-3 flex flex-col gap-1">
          <MapButton label="Zoom in" onClick={() => setTransform((t) => zoomAt(t, 1.4, WIDTH / 2, HEIGHT / 2))}>+</MapButton>
          <MapButton label="Zoom out" onClick={() => setTransform((t) => zoomAt(t, 1 / 1.4, WIDTH / 2, HEIGHT / 2))}>−</MapButton>
          <MapButton label="Reset view" onClick={() => setTransform(IDENTITY)}>⟲</MapButton>
        </div>
        {active ? (
          <div role="status" className="pointer-events-none absolute bottom-3 left-3 rounded-lg border border-white/10 bg-slate-900/85 px-3 py-2 text-sm text-slate-100 shadow backdrop-blur">
            <p className="font-semibold">{active.city}, {active.country_code}</p>
            <p>{active.open_jobs} open jobs at {active.companies.length} {active.companies.length === 1 ? "company" : "companies"}</p>
          </div>
        ) : null}
        {failed ? <p className="absolute left-3 top-3 rounded bg-warning/10 px-2 py-1 text-xs text-warning">Map outline unavailable; cities are still shown.</p> : null}
        <p className="absolute bottom-1 right-3 text-[11px] text-slate-400">Natural Earth (public domain)</p>
      </div>
      <aside className="rounded-xl border bg-card p-4 text-sm text-card-foreground" aria-live="polite">
        {chosen ? (
          <>
            <h3 className="font-semibold">{chosen.city}, {chosen.country_code}</h3>
            <p className="text-muted-foreground">{chosen.open_jobs} open jobs, {chosen.company_count ?? chosen.companies.length} companies</p>
            <ul className="mt-3 space-y-1">
              {listed.map((company) => (
                <li key={company.id} className="flex justify-between gap-2">
                  <Link href={`/companies/${company.id}`} className="flex min-w-0 items-center gap-2 font-medium text-primary hover:underline">
                    <LogoBadge name={company.name} logoUrl={company.logo_url} size={22} />
                    <span className="truncate">{company.name}</span>
                  </Link>
                  <span className="shrink-0 text-muted-foreground">{company.open_jobs}</span>
                </li>
              ))}
            </ul>
            {!showAll && chosen.companies.length > LIST_CAP ? (
              <button type="button" onClick={() => setShowAll(true)} className="mt-3 text-sm font-semibold text-primary hover:underline">Show all {chosen.companies.length}</button>
            ) : null}
          </>
        ) : (
          <p className="text-muted-foreground">Select a city to list its companies. Circle size shows open jobs. Scroll or use the buttons to zoom, drag to pan.</p>
        )}
        {unmappedJobs > 0 ? <p className="mt-4 text-xs text-muted-foreground">{unmappedJobs} jobs have no known city and are not on the map.</p> : null}
      </aside>
    </div>
  );
}
function MapButton({ label, onClick, children }: { label: string; onClick: () => void; children: React.ReactNode }) {
  return (
    <button type="button" aria-label={label} onClick={onClick} className="h-8 w-8 rounded-md border border-white/10 bg-slate-900/85 text-lg font-semibold text-slate-100 shadow-sm hover:bg-slate-800">
      {children}
    </button>
  );
}
function clampTransform(t: Transform): Transform {
  const minX = WIDTH - WIDTH * t.k;
  const minY = HEIGHT - HEIGHT * t.k;
  return { k: t.k, x: Math.min(0, Math.max(minX, t.x)), y: Math.min(0, Math.max(minY, t.y)) };
}
function zoomAt(t: Transform, factor: number, px: number, py: number): Transform {
  const k = Math.min(12, Math.max(1, t.k * factor));
  const ratio = k / t.k;
  return clampTransform({ k, x: px - (px - t.x) * ratio, y: py - (py - t.y) * ratio });
}
