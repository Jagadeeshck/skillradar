"use client";
import cytoscape from "cytoscape";
import { useEffect, useMemo, useRef } from "react";
import { CAREER_PALETTE, GRAPH_PANEL, careerNodeColour, columnLayout, type CareerGraphNode, type CareerGraphResponse } from "@skillradar/shared";
export const CAREER_CANVAS = { width: 900, height: 600 };
const SIZE: Record<CareerGraphNode["kind"], number> = { profile: 40, role: 36, location: 32, company: 32, job: 24 };
const controlClass = "rounded-md border border-slate-600 bg-slate-900/85 px-2.5 py-1 text-sm font-medium text-slate-100 hover:bg-slate-800 focus-visible:outline focus-visible:outline-2 focus-visible:outline-cyan-300";
/**
 * Columns left to right: profile, role, location, company, job. Cytoscape is created in an effect and destroyed in the
 * cleanup, so it only runs in the browser. The same nodes are listed in the List view.
 */
export default function CareerGraphCanvas({ graph, selectedId, onSelect }: { graph: CareerGraphResponse; selectedId: string | null; onSelect: (id: string | null) => void }) {
  const container = useRef<HTMLDivElement>(null);
  const cyRef = useRef<cytoscape.Core | null>(null);
  const onSelectRef = useRef(onSelect);
  const selectedRef = useRef(selectedId);
  const positions = useMemo(() => columnLayout(graph.nodes, CAREER_CANVAS), [graph.nodes]);
  useEffect(() => {
    onSelectRef.current = onSelect;
  }, [onSelect]);
  useEffect(() => {
    if (!container.current) return;
    const cy = cytoscape({
      container: container.current,
      elements: [
        ...graph.nodes.map((node) => ({
          group: "nodes" as const,
          data: { id: node.id, label: node.fit != null ? `${node.label} (${node.fit}%)` : node.label, colour: careerNodeColour(node), size: SIZE[node.kind] },
          position: positions.get(node.id) ?? { x: 0, y: 0 },
        })),
        ...graph.edges.map((edge, index) => ({ group: "edges" as const, data: { id: `e${index}`, source: edge.source, target: edge.target } })),
      ],
      layout: { name: "preset" },
      style: [
        {
          selector: "node",
          style: {
            "background-color": "data(colour)",
            width: "data(size)",
            height: "data(size)",
            label: "data(label)",
            "font-size": 11,
            "min-zoomed-font-size": 8,
            "text-valign": "bottom",
            "text-margin-y": 4,
            "text-wrap": "ellipsis",
            "text-max-width": "150px",
            color: GRAPH_PANEL.label,
            "text-outline-width": 2,
            "text-outline-color": GRAPH_PANEL.outline,
            "text-outline-opacity": GRAPH_PANEL.outlineOpacity,
            "border-width": 1,
            "border-color": GRAPH_PANEL.outline,
          },
        },
        { selector: "edge", style: { width: 1.5, "line-color": GRAPH_PANEL.edge, opacity: 0.45, "curve-style": "bezier" } },
        { selector: "node:selected", style: { "border-width": 4, "border-color": GRAPH_PANEL.selected, "z-index": 10 } },
      ],
      minZoom: 0.3,
      maxZoom: 3,
      wheelSensitivity: 0.3,
    });
    cy.on("tap", "node", (event) => onSelectRef.current(event.target.id()));
    cy.on("tap", (event) => {
      if (event.target === cy) onSelectRef.current(null);
    });
    cyRef.current = cy;
    cy.fit(undefined, 36);
    if (selectedRef.current) cy.getElementById(selectedRef.current).select();
    return () => {
      cyRef.current = null;
      cy.destroy();
    };
  }, [graph, positions]);
  useEffect(() => {
    selectedRef.current = selectedId;
    const cy = cyRef.current;
    if (!cy) return;
    cy.elements().unselect();
    if (selectedId) cy.getElementById(selectedId).select();
  }, [selectedId]);
  const zoomBy = (factor: number) => {
    const cy = cyRef.current;
    if (!cy) return;
    cy.zoom({ level: Math.min(3, Math.max(0.3, cy.zoom() * factor)), renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 } });
  };
  return (
    <div className="relative overflow-hidden rounded-xl border border-slate-700" style={{ backgroundImage: `linear-gradient(135deg, ${GRAPH_PANEL.from}, ${GRAPH_PANEL.to})` }}>
      <div ref={container} role="img" aria-label="Career graph from your profile to roles, locations, companies and jobs. The same nodes are listed in the List view." className="h-[600px] w-full" />
      <div className="absolute right-3 top-3 flex flex-wrap gap-1.5" role="group" aria-label="Graph controls">
        <button type="button" className={controlClass} onClick={() => zoomBy(1.3)} aria-label="Zoom in">+</button>
        <button type="button" className={controlClass} onClick={() => zoomBy(1 / 1.3)} aria-label="Zoom out">−</button>
        <button type="button" className={controlClass} onClick={() => cyRef.current?.fit(undefined, 36)}>Fit</button>
      </div>
      <ul className="absolute bottom-3 left-3 space-y-1 rounded-lg border border-slate-700 bg-slate-900/85 px-3 py-2 text-xs text-slate-200" aria-label="Legend">
        {[
          [CAREER_PALETTE.profile, "You"],
          [CAREER_PALETTE.role, "Role family"],
          [CAREER_PALETTE.location, "Location"],
          [CAREER_PALETTE.company, "Company"],
          [GRAPH_PANEL.jobHigh, "Job, strong fit"],
          [GRAPH_PANEL.jobLow, "Job, weaker fit"],
        ].map(([colour, name]) => (
          <li key={name} className="flex items-center gap-2"><span aria-hidden className="inline-block h-2.5 w-2.5 rounded-full" style={{ backgroundColor: colour }} />{name}</li>
        ))}
      </ul>
    </div>
  );
}
