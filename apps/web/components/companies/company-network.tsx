"use client";
import { canvas, type CompanyGraph } from "@skillradar/shared";
import cytoscape from "cytoscape";
import { useRouter } from "next/navigation";
import { useEffect, useRef } from "react";
import { initialsBadgeDataUri, logoSrc } from "@/lib/logo";
export const NETWORK_COMPANY_CAP = 300;
const TOP_LABELS = 15;
const COMPANY_COLOUR = canvas.company;
const SKILL_COLOUR = canvas.skill;
/** Company nodes are sized by open jobs, skill nodes stay small. Only company and skill ids that appear in the data are used. */
export function buildElements(graph: CompanyGraph): cytoscape.ElementDefinition[] {
  const companies = graph.companies.slice(0, NETWORK_COMPANY_CAP);
  const ids = new Set(companies.map((company) => company.id));
  const edges = graph.edges.filter((edge) => ids.has(edge.company_id));
  const usedSkills = new Set(edges.map((edge) => edge.skill));
  const maxJobs = Math.max(1, ...companies.map((company) => company.open_jobs));
  const ranked = [...companies].sort((a, b) => b.open_jobs - a.open_jobs);
  const top = new Set(ranked.slice(0, TOP_LABELS).map((company) => company.id));
  const elements: cytoscape.ElementDefinition[] = [];
  companies.forEach((company, index) => {
    // Deterministic start positions (a spiral) so the layout does not depend on Math.random.
    const angle = index * 2.399963;
    const radius = 18 * Math.sqrt(index + 1);
    elements.push({
      group: "nodes",
      data: { id: `c${company.id}`, kind: "company", companyId: company.id, label: company.name, size: 24 + 30 * Math.sqrt(company.open_jobs / maxJobs), logo: logoSrc(company.logo_url) ?? initialsBadgeDataUri(company.name), fallback: initialsBadgeDataUri(company.name), hasLogo: logoSrc(company.logo_url) !== null },
      position: { x: radius * Math.cos(angle), y: radius * Math.sin(angle) },
      classes: top.has(company.id) ? "company top" : "company",
    });
  });
  graph.skills.filter((skill) => usedSkills.has(skill.name)).forEach((skill, index) => {
    const angle = index * 2.399963;
    elements.push({ group: "nodes", data: { id: `s:${skill.name}`, kind: "skill", label: skill.name, size: 16 }, position: { x: 300 * Math.cos(angle), y: 300 * Math.sin(angle) }, classes: "skill top" });
  });
  edges.forEach((edge, index) => {
    if (usedSkills.has(edge.skill)) elements.push({ group: "edges", data: { id: `e${index}`, source: `c${edge.company_id}`, target: `s:${edge.skill}`, weight: edge.jobs } });
  });
  return elements;
}
/** Cytoscape is created in an effect and destroyed in the cleanup, so it only ever runs in the browser. */
export default function CompanyNetwork({ graph }: { graph: CompanyGraph }) {
  const container = useRef<HTMLDivElement>(null);
  const router = useRouter();
  const routerRef = useRef(router);
  useEffect(() => {
    routerRef.current = router;
  }, [router]);
  useEffect(() => {
    if (!container.current) return;
    const cy = cytoscape({
      container: container.current,
      elements: buildElements(graph),
      layout: { name: "cose", animate: false, randomize: false, numIter: 400, nodeRepulsion: () => 9000, idealEdgeLength: () => 70, gravity: 0.5, fit: true, padding: 24 } as cytoscape.LayoutOptions,
      style: [
        { selector: "node", style: { width: "data(size)", height: "data(size)", label: "", "font-size": 11, "text-valign": "bottom", "text-margin-y": 3, color: canvas.label, "text-background-color": canvas.ocean, "text-background-opacity": 0.85, "text-background-padding": "2px" } },
        { selector: ".company", style: { "background-color": canvas.nodeBackground, "background-image": "data(logo)", "background-fit": "cover", "background-clip": "node", "border-width": 2, "border-color": COMPANY_COLOUR } },
        { selector: ".skill", style: { "background-color": SKILL_COLOUR, shape: "diamond" } },
        { selector: ".top, .shown", style: { label: "data(label)" } },
        { selector: "edge", style: { width: 1, "line-color": canvas.edge, opacity: 0.45, "curve-style": "haystack" } },
        { selector: ".dim", style: { opacity: 0.15 } },
        { selector: "node:selected", style: { "border-width": 3, "border-color": canvas.selected } },
      ],
      minZoom: 0.2,
      maxZoom: 4,
      wheelSensitivity: 0.3,
      textureOnViewport: true,
      hideEdgesOnViewport: true,
    });
    // A logo that fails to load becomes the initials badge, so a company node is never blank.
    cy.nodes(".company").forEach((node) => {
      if (!node.data("hasLogo")) return;
      const probe = new Image();
      probe.onerror = () => node.data("logo", node.data("fallback"));
      probe.src = node.data("logo");
    });
    cy.on("mouseover", "node", (event) => {
      const node = event.target as cytoscape.NodeSingular;
      const near = node.closedNeighborhood();
      cy.elements().not(near).addClass("dim");
      node.addClass("shown");
      node.neighborhood("node").addClass("shown");
      container.current?.style.setProperty("cursor", node.data("kind") === "company" ? "pointer" : "default");
    });
    cy.on("mouseout", "node", () => {
      cy.elements().removeClass("dim shown");
      container.current?.style.removeProperty("cursor");
    });
    cy.on("tap", "node.company", (event) => {
      routerRef.current.push(`/companies/${(event.target as cytoscape.NodeSingular).data("companyId")}`);
    });
    return () => cy.destroy();
  }, [graph]);
  const shown = Math.min(graph.companies.length, NETWORK_COMPANY_CAP);
  return (
    <div>
      <div ref={container} role="img" aria-label={`Network of ${shown} companies linked to the skills they hire for. The same companies are listed in the table below.`} className="h-[600px] w-full rounded-xl border border-slate-800" style={{ background: canvas.ocean }} />
      <p className="mt-2 text-xs text-muted-foreground">
        Round badges are companies (logo, or initials when there is none), sized by open jobs. Cyan diamonds are skills. Hover to see names, click a company to open its profile.
        {graph.capped || graph.companies.length >= NETWORK_COMPANY_CAP ? ` Showing the ${NETWORK_COMPANY_CAP} busiest companies.` : ""}
      </p>
    </div>
  );
}
