"use client";
import cytoscape from "cytoscape";
import { useEffect, useRef } from "react";
import { radialLayout, type GraphNode, type SkillNetworkResponse } from "@skillradar/shared";
export const CANVAS_SIZE = { width: 900, height: 600 };
export const STATUS_COLOURS = { strong: "#16a34a", partial: "#f59e0b", missing: "#dc2626" } as const;
const USER_COLOUR = "#1d4ed8";
const CLUSTER_COLOUR = "#64748b";
/** Job nodes go from pale blue (low score) to deep blue (high score). */
export function jobColour(score: number | null | undefined): string {
  const s = Math.min(1, Math.max(0, score ?? 0));
  return `hsl(215, 80%, ${Math.round(85 - 45 * s)}%)`;
}
function colourFor(node: GraphNode): string {
  if (node.type === "user") return USER_COLOUR;
  if (node.type === "cluster") return CLUSTER_COLOUR;
  if (node.type === "skill") return STATUS_COLOURS[node.status ?? "missing"];
  return jobColour(node.score);
}
function sizeFor(node: GraphNode): number {
  if (node.type === "user") return 36;
  if (node.type === "cluster") return 22 + Math.min(18, Math.sqrt(node.count ?? 0) * 2);
  return node.type === "skill" ? 18 : 14;
}
/** Cytoscape is created in an effect and destroyed in the cleanup, so it only ever runs in the browser. */
export default function GraphCanvas({ network, selectedId, onSelect }: { network: SkillNetworkResponse; selectedId: string | null; onSelect: (node: GraphNode | null) => void }) {
  const container = useRef<HTMLDivElement>(null);
  const cyRef = useRef<cytoscape.Core | null>(null);
  const onSelectRef = useRef(onSelect);
  useEffect(() => {
    onSelectRef.current = onSelect;
  }, [onSelect]);
  useEffect(() => {
    if (!container.current) return;
    const positions = radialLayout(network, CANVAS_SIZE);
    const byId = new Map(network.nodes.map((node) => [node.id, node]));
    const cy = cytoscape({
      container: container.current,
      elements: [
        ...network.nodes.map((node) => ({
          group: "nodes" as const,
          data: { id: node.id, label: node.type === "job" ? (node.title ?? node.label) : node.label, colour: colourFor(node), size: sizeFor(node) },
          position: positions[node.id] ?? { x: 0, y: 0 },
        })),
        ...network.edges.map((edge, index) => ({
          group: "edges" as const,
          data: { id: `e${index}`, source: edge.source, target: edge.target, width: 1 + Math.min(1, Math.max(0, edge.weight)) * 4 },
        })),
      ],
      layout: { name: "preset" },
      style: [
        { selector: "node", style: { "background-color": "data(colour)", width: "data(size)", height: "data(size)", label: "data(label)", "font-size": 10, "min-zoomed-font-size": 9, "text-valign": "bottom", "text-margin-y": 3, color: "#0f172a" } },
        { selector: "edge", style: { width: "data(width)", "line-color": "#cbd5e1", opacity: 0.6, "curve-style": "haystack" } },
        { selector: "node:selected", style: { "border-width": 3, "border-color": "#0f172a" } },
      ],
      minZoom: 0.3,
      maxZoom: 3,
      textureOnViewport: true,
      hideEdgesOnViewport: true,
      motionBlur: false,
      wheelSensitivity: 0.3,
    });
    cy.on("tap", "node", (event) => onSelectRef.current(byId.get(event.target.id()) ?? null));
    cy.on("tap", (event) => {
      if (event.target === cy) onSelectRef.current(null);
    });
    cyRef.current = cy;
    return () => {
      cyRef.current = null;
      cy.destroy();
    };
  }, [network]);
  useEffect(() => {
    const cy = cyRef.current;
    if (!cy) return;
    cy.elements().unselect();
    if (selectedId) cy.getElementById(selectedId).select();
  }, [selectedId, network]);
  return <div ref={container} role="img" aria-label="Skill network graph. The same nodes are listed below the graph." className="h-[600px] w-full rounded-xl border bg-white" />;
}
