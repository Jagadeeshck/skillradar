"use client";
import cytoscape from "cytoscape";
import { useEffect, useMemo, useRef, useState } from "react";
import { GRAPH_PANEL, labelPolicy, neighbourIds, panelNodeColour, sectorLayout, topImportanceIds, type GraphNode, type SkillNetworkResponse } from "@skillradar/shared";

export const CANVAS_SIZE = { width: 900, height: 600 };
export const STATUS_COLOURS = { strong: GRAPH_PANEL.strong, partial: GRAPH_PANEL.partial, missing: GRAPH_PANEL.missing } as const;

function sizeFor(node: GraphNode): number {
  if (node.type === "user") return 38;
  if (node.type === "cluster") return 22 + Math.min(16, Math.sqrt(node.count ?? 0) * 2);
  return node.type === "skill" ? 20 : 14 + 10 * Math.min(1, Math.max(0, node.score ?? 0));
}

const controlClass = "rounded-md border border-slate-600 bg-slate-900/85 px-2.5 py-1 text-sm font-medium text-slate-100 hover:bg-slate-800 focus-visible:outline focus-visible:outline-2 focus-visible:outline-cyan-300";

/**
 * Cytoscape is created in an effect and destroyed in the cleanup, so it only ever runs in the browser.
 * The panel is always dark (independent of the page theme) and labels are drawn by labelPolicy only.
 */
export default function GraphCanvas({
  network,
  selectedId,
  onSelect,
  onExpand,
  onShowMore,
  hiddenCount,
}: {
  network: SkillNetworkResponse;
  selectedId: string | null;
  onSelect: (node: GraphNode | null) => void;
  onExpand: (node: GraphNode) => void;
  onShowMore: () => void;
  hiddenCount: number;
}) {
  const container = useRef<HTMLDivElement>(null);
  const cyRef = useRef<cytoscape.Core | null>(null);
  const hovered = useRef<string | null>(null);
  const selectedRef = useRef<string | null>(selectedId);
  const onSelectRef = useRef(onSelect);
  const onExpandRef = useRef(onExpand);
  const [labelCount, setLabelCount] = useState(0);
  const topIds = useMemo(() => topImportanceIds(network.nodes), [network]);
  const topRef = useRef(topIds);
  const refreshRef = useRef<(() => void) | null>(null);
  useEffect(() => {
    onSelectRef.current = onSelect;
    onExpandRef.current = onExpand;
    topRef.current = topIds;
  }, [onSelect, onExpand, topIds]);

  useEffect(() => {
    if (!container.current) return;
    const positions = sectorLayout(network, CANVAS_SIZE);
    const byId = new Map(network.nodes.map((node) => [node.id, node]));
    const cy = cytoscape({
      container: container.current,
      elements: [
        ...network.nodes.map((node) => ({
          group: "nodes" as const,
          data: { id: node.id, label: node.type === "job" ? (node.title ?? node.label) : node.label, colour: panelNodeColour(node), size: sizeFor(node) },
          position: positions[node.id] ?? { x: 0, y: 0 },
        })),
        ...network.edges.map((edge, index) => ({
          group: "edges" as const,
          data: { id: `e${index}`, source: edge.source, target: edge.target, width: 1 + Math.min(1, Math.max(0, edge.weight)) * 2 },
        })),
      ],
      layout: { name: "preset" },
      style: [
        {
          selector: "node",
          style: {
            "background-color": "data(colour)",
            width: "data(size)",
            height: "data(size)",
            label: "",
            "font-size": 11,
            "min-zoomed-font-size": 8,
            "text-valign": "bottom",
            "text-margin-y": 4,
            "text-wrap": "ellipsis",
            "text-max-width": "140px",
            color: GRAPH_PANEL.label,
            "text-outline-width": 2,
            "text-outline-color": GRAPH_PANEL.outline,
            "text-outline-opacity": GRAPH_PANEL.outlineOpacity,
            "border-width": 1,
            "border-color": GRAPH_PANEL.outline,
          },
        },
        { selector: "node.lbl", style: { label: "data(label)" } },
        { selector: "edge", style: { width: "data(width)", "line-color": GRAPH_PANEL.edge, opacity: 0.14, "curve-style": "haystack" } },
        { selector: "edge.hl", style: { "line-color": GRAPH_PANEL.edgeActive, opacity: 0.85 } },
        { selector: "node:selected", style: { "border-width": 4, "border-color": GRAPH_PANEL.selected, "z-index": 10 } },
      ],
      minZoom: 0.3,
      maxZoom: 3,
      textureOnViewport: true,
      hideEdgesOnViewport: true,
      motionBlur: false,
      wheelSensitivity: 0.3,
    });

    // Labels and highlighted edges follow the hovered and selected nodes.
    const refresh = () => {
      const focus = selectedRef.current;
      const neighbours = new Set(focus ? neighbourIds(network, focus) : []);
      let count = 0;
      cy.batch(() => {
        cy.nodes().forEach((n) => {
          const data = byId.get(n.id());
          const on = data ? labelPolicy(data, { selectedId: focus, hoveredId: hovered.current, neighbours, topIds: topRef.current }) : false;
          n.toggleClass("lbl", on);
          if (on) count += 1;
        });
        cy.edges().forEach((e) => {
          const ends = [e.source().id(), e.target().id()];
          const active = [focus, hovered.current].some((id) => id !== null && ends.includes(id));
          e.toggleClass("hl", active);
        });
      });
      setLabelCount(count);
    };
    cy.on("mouseover", "node", (event) => {
      hovered.current = event.target.id();
      refresh();
    });
    cy.on("mouseout", "node", () => {
      hovered.current = null;
      refresh();
    });
    cy.on("tap", "node", (event) => {
      const node = byId.get(event.target.id());
      if (!node) return;
      onSelectRef.current(node);
      if (node.type !== "cluster") onExpandRef.current(node);
    });
    cy.on("tap", (event) => {
      if (event.target === cy) onSelectRef.current(null);
    });
    cyRef.current = cy;
    cy.fit(undefined, 36);
    refreshRef.current = refresh;
    refresh();
    return () => {
      cyRef.current = null;
      refreshRef.current = null;
      cy.destroy();
    };
  }, [network]);

  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;
    selectedRef.current = selectedId;
    cy.elements().unselect();
    if (selectedId) {
      const target = cy.getElementById(selectedId);
      if (target.nonempty()) {
        target.select();
        cy.animate({ center: { eles: target }, duration: 250 });
      }
    }
    refreshRef.current?.();
  }, [selectedId, network]);

  const zoomBy = (factor: number) => {
    const cy = cyRef.current;
    if (!cy) return;
    cy.zoom({ level: Math.min(3, Math.max(0.3, cy.zoom() * factor)), renderedPosition: { x: cy.width() / 2, y: cy.height() / 2 } });
  };
  const fit = () => cyRef.current?.fit(undefined, 36);
  const reset = () => {
    const cy = cyRef.current;
    if (!cy) return;
    cy.elements().unselect();
    onSelectRef.current(null);
    cy.fit(undefined, 36);
  };

  return (
    <div className="relative overflow-hidden rounded-xl border border-slate-700" style={{ backgroundImage: `linear-gradient(135deg, ${GRAPH_PANEL.from}, ${GRAPH_PANEL.to})` }}>
      <div ref={container} role="img" aria-label="Skill network graph. The same nodes are listed in the List tab." data-label-count={labelCount} className="h-[600px] w-full" />
      <div className="absolute right-3 top-3 flex flex-wrap gap-1.5" role="group" aria-label="Graph controls">
        <button type="button" className={controlClass} onClick={() => zoomBy(1.3)} aria-label="Zoom in">+</button>
        <button type="button" className={controlClass} onClick={() => zoomBy(1 / 1.3)} aria-label="Zoom out">−</button>
        <button type="button" className={controlClass} onClick={fit}>Fit</button>
        <button type="button" className={controlClass} onClick={reset}>Reset</button>
        {hiddenCount > 0 ? <button type="button" className={controlClass} onClick={onShowMore}>Show more (+20)</button> : null}
      </div>
      <ul className="absolute bottom-3 left-3 space-y-1 rounded-lg border border-slate-700 bg-slate-900/85 px-3 py-2 text-xs text-slate-200" aria-label="Legend">
        {[
          [GRAPH_PANEL.user, "You"],
          [GRAPH_PANEL.strong, "Skill you have"],
          [GRAPH_PANEL.partial, "Related skill"],
          [GRAPH_PANEL.missing, "Missing skill"],
          [GRAPH_PANEL.jobHigh, "Job, strong match"],
          [GRAPH_PANEL.jobLow, "Job, weaker match"],
          [GRAPH_PANEL.cluster, "Role family"],
        ].map(([colour, name]) => (
          <li key={name} className="flex items-center gap-2"><span aria-hidden className="inline-block h-2.5 w-2.5 rounded-full" style={{ backgroundColor: colour }} />{name}</li>
        ))}
      </ul>
    </div>
  );
}
