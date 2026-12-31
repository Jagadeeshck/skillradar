"use client";
import type { CompanyGraphCity } from "@skillradar/shared";
import { LngLatBounds, Map as MapLibreMap } from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import Link from "next/link";
import { useEffect, useMemo, useRef, useState } from "react";
import { LogoBadge } from "@/components/companies/logo-badge";
import { cityKey } from "@/lib/companies";
import { BADGE, BIG_BADGE, COMPANY_ZOOM, MAP_ATTRIBUTION, OPEN_STYLE_URL, layoutMarkers, rolesLabel, summarise, type MapMarker } from "@/lib/company-map";

const LIST_CAP = 50;
const EUROPE_CENTRE: [number, number] = [8, 50];
const MARGIN = 120;

type View = { markers: MapMarker[]; zoom: number; width: number; height: number };

/**
 * Dark vector map (OpenFreeMap / OpenMapTiles) with company logo badges laid over it. Badges are plain DOM positioned
 * from the map projection, so they stay accessible links. Zoomed out, nearby cities cluster; zoomed in, they open up.
 */
export default function CompanyMapGl({ cities, unmappedJobs, totalCompanies }: { cities: CompanyGraphCity[]; unmappedJobs: number; totalCompanies?: number }) {
  const container = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MapLibreMap | null>(null);
  const [view, setView] = useState<View>({ markers: [], zoom: 0, width: 0, height: 0 });
  const [selected, setSelected] = useState<string | null>(null);
  const [showAll, setShowAll] = useState(false);
  const [baseMapFailed, setBaseMapFailed] = useState(false);
  const summary = useMemo(() => summarise(cities, selected, totalCompanies), [cities, selected, totalCompanies]);
  const chosen = cities.find((city) => cityKey(city) === selected) ?? null;

  useEffect(() => {
    const element = container.current;
    if (!element) return;
    const map = new MapLibreMap({ container: element, style: OPEN_STYLE_URL, center: EUROPE_CENTRE, zoom: 3.4, minZoom: 2, maxZoom: 14, attributionControl: false });
    mapRef.current = map;
    function recompute() {
      const box = element!.getBoundingClientRect();
      const zoom = map.getZoom();
      const markers = layoutMarkers(cities, zoom, (lon, lat) => {
        const point = map.project([lon, lat]);
        return { x: point.x, y: point.y };
      }).filter((marker) => marker.x > -MARGIN && marker.y > -MARGIN && marker.x < box.width + MARGIN && marker.y < box.height + MARGIN);
      setView({ markers, zoom, width: box.width, height: box.height });
    }
    map.on("load", () => {
      if (cities.length > 0) {
        const bounds = new LngLatBounds();
        cities.forEach((city) => bounds.extend([city.lon, city.lat]));
        map.fitBounds(bounds, { padding: 80, maxZoom: 6, duration: 0 });
      }
      recompute();
    });
    map.on("move", recompute);
    map.on("resize", recompute);
    map.on("error", () => setBaseMapFailed(true));
    return () => {
      mapRef.current = null;
      map.remove();
    };
  }, [cities]);

  function openCity(marker: Extract<MapMarker, { kind: "cluster" }>) {
    setSelected(cityKey(marker.city));
    setShowAll(false);
    const map = mapRef.current;
    if (!map) return;
    const target = marker.cityCount > 1 ? Math.min(map.getZoom() + 2, COMPANY_ZOOM - 0.5) : COMPANY_ZOOM + 0.5;
    map.easeTo({ center: [marker.city.lon, marker.city.lat], zoom: Math.max(target, map.getZoom()), duration: 600 });
  }

  const listed = chosen ? (showAll ? chosen.companies : chosen.companies.slice(0, LIST_CAP)) : [];
  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_300px]">
      <div className="relative overflow-hidden rounded-xl border border-slate-800 bg-[#0c0c0c]">
        <div ref={container} className="h-[560px] w-full" role="group" aria-label="Dark map of companies hiring by city. The same companies are listed in the table below." />
        <div className="pointer-events-none absolute inset-0 overflow-hidden" data-testid="map-markers">
          {view.markers.map((marker) => (marker.kind === "cluster" ? <ClusterBadge key={marker.id} marker={marker} active={cityKey(marker.city) === selected} onOpen={() => openCity(marker)} /> : <CompanyBadge key={marker.id} marker={marker} />))}
        </div>
        <section aria-label="Region summary" className="absolute left-3 top-3 w-60 rounded-xl border border-white/10 bg-slate-900/85 p-3 text-slate-100 shadow-lg backdrop-blur" data-testid="region-card">
          <p className="text-[11px] uppercase tracking-wide text-slate-400">{summary.subtitle ?? "Region"}</p>
          <h3 className="text-lg font-semibold leading-tight">{summary.title}</h3>
          <dl className="mt-2 grid grid-cols-2 gap-2 text-center">
            <div className="rounded-lg bg-white/5 px-2 py-1"><dt className="text-[11px] text-slate-400">Companies hiring</dt><dd className="text-base font-semibold">{summary.companies}</dd></div>
            <div className="rounded-lg bg-white/5 px-2 py-1"><dt className="text-[11px] text-slate-400">Open roles</dt><dd className="text-base font-semibold">{summary.roles}</dd></div>
          </dl>
          {summary.comparison ? <p className="mt-2 text-xs text-cyan-300">{summary.comparison}</p> : null}
        </section>
        <div className="absolute right-3 top-3 flex flex-col gap-1">
          <MapButton label="Zoom in" onClick={() => mapRef.current?.zoomIn()}>+</MapButton>
          <MapButton label="Zoom out" onClick={() => mapRef.current?.zoomOut()}>−</MapButton>
          <MapButton label="Reset view" onClick={() => { setSelected(null); mapRef.current?.easeTo({ center: EUROPE_CENTRE, zoom: 4, duration: 500 }); }}>⟲</MapButton>
        </div>
        {baseMapFailed ? <p className="absolute bottom-8 left-3 rounded bg-warning/10 px-2 py-1 text-xs text-warning">Base map unavailable. Company badges are still shown.</p> : null}
        <p className="absolute bottom-1 right-2 rounded bg-black/50 px-1.5 text-[11px] text-slate-300" data-testid="map-attribution">
          <a href="https://openfreemap.org" target="_blank" rel="noreferrer" className="hover:underline">© OpenFreeMap</a>{" "}
          <a href="https://www.openmaptiles.org/" target="_blank" rel="noreferrer" className="hover:underline">© OpenMapTiles</a>{" "}
          <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer" className="hover:underline">© OpenStreetMap contributors</a>
        </p>
        <span className="sr-only">{MAP_ATTRIBUTION}</span>
      </div>
      <aside className="rounded-xl border bg-card p-4 text-sm text-card-foreground" aria-live="polite">
        {chosen ? (
          <>
            <h3 className="font-semibold">{chosen.city}, {chosen.country_code}</h3>
            <p className="text-muted-foreground">{rolesLabel(chosen.open_jobs)}, {chosen.company_count ?? chosen.companies.length} companies</p>
            <ul className="mt-3 space-y-1.5">
              {listed.map((company) => (
                <li key={company.id} className="flex items-center justify-between gap-2">
                  <Link href={`/companies/${company.id}`} className="flex min-w-0 items-center gap-2 font-medium text-primary hover:underline">
                    <LogoBadge name={company.name} logoUrl={company.logo_url} size={22} />
                    <span className="truncate">{company.name}</span>
                  </Link>
                  <span className="shrink-0 text-muted-foreground">{company.open_jobs}</span>
                </li>
              ))}
            </ul>
            {!showAll && chosen.companies.length > LIST_CAP ? <button type="button" onClick={() => setShowAll(true)} className="mt-3 text-sm font-semibold text-primary hover:underline">Show all {chosen.companies.length}</button> : null}
          </>
        ) : (
          <p className="text-muted-foreground">Select a city bubble to list its companies. Zoom in to see each company. Badges with a green dot are hiring now.</p>
        )}
        {unmappedJobs > 0 ? <p className="mt-4 text-xs text-muted-foreground">{unmappedJobs} jobs have no known city and are not on the map.</p> : null}
      </aside>
    </div>
  );
}

function ClusterBadge({ marker, active, onOpen }: { marker: Extract<MapMarker, { kind: "cluster" }>; active: boolean; onOpen: () => void }) {
  const name = marker.lead?.name ?? marker.city.city;
  const label = marker.cityCount > 1 ? `${marker.city.city} +${marker.cityCount - 1}` : marker.city.city;
  return (
    <button
      type="button"
      onClick={onOpen}
      aria-pressed={active}
      aria-label={`${label}: ${rolesLabel(marker.roles)}. Open to see companies.`}
      className="pointer-events-auto absolute flex -translate-x-1/2 -translate-y-1/2 flex-col items-center gap-1 outline-none focus-visible:ring-2 focus-visible:ring-cyan-300"
      style={{ left: marker.x, top: marker.y }}
    >
      <span className="relative">
        <LogoBadge name={name} logoUrl={marker.lead?.logo_url} size={BIG_BADGE} hiring />
        <span className="absolute -right-2 -top-2 min-w-6 rounded-full bg-indigo-500 px-1.5 text-center text-[11px] font-semibold leading-5 text-white ring-2 ring-slate-900">{marker.roles}</span>
      </span>
      <span className="whitespace-nowrap rounded-full bg-slate-900/85 px-2 py-0.5 text-xs font-semibold text-slate-100">{label}</span>
    </button>
  );
}

function CompanyBadge({ marker }: { marker: Extract<MapMarker, { kind: "company" }> }) {
  const { company } = marker;
  const size = marker.big ? BIG_BADGE : BADGE;
  return (
    <Link
      href={`/companies/${company.id}`}
      aria-label={`${company.name}, ${rolesLabel(company.open_jobs)} in ${marker.city.city}`}
      className="pointer-events-auto absolute flex items-center gap-1.5 outline-none focus-visible:ring-2 focus-visible:ring-cyan-300"
      style={{ left: marker.x - size / 2, top: marker.y - size / 2 }}
    >
      {marker.pill ? <span className="absolute -top-7 left-0 whitespace-nowrap rounded-full bg-indigo-500 px-2 py-0.5 text-xs font-semibold text-white shadow">{marker.pill}</span> : null}
      <LogoBadge name={company.name} logoUrl={company.logo_url} size={size} hiring />
      <span className="max-w-32 truncate whitespace-nowrap rounded bg-slate-900/80 px-1.5 text-xs font-medium text-slate-100">{company.name}</span>
    </Link>
  );
}

function MapButton({ label, onClick, children }: { label: string; onClick: () => void; children: React.ReactNode }) {
  return (
    <button type="button" aria-label={label} onClick={onClick} className="h-8 w-8 rounded-md border border-white/10 bg-slate-900/85 text-lg font-semibold text-slate-100 shadow-sm hover:bg-slate-800">
      {children}
    </button>
  );
}
