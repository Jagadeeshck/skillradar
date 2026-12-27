import type { AtsMapping, FieldKind, FieldMapping } from "../types";
import { NEVER_FILL_TYPES, containsPhrase, isSensitiveText, normalise } from "./sensitive";

export type Control = HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement;
/** A text-like control, or the container of a radio group (fieldset or role=radiogroup). */
export type Target = Control | HTMLElement;

export interface Candidate {
  target: Target;
  order: number;
}

export interface Resolution {
  field: FieldMapping;
  target: Target;
  score: number;
}

export interface ResolveResult {
  resolved: Resolution[];
  unresolved: FieldMapping[];
  /** Controls that look sensitive (diversity, consent and so on). They are never filled. */
  sensitive: Target[];
}

const TEXT_INPUT_TYPES = new Set(["", "text", "email", "tel", "url", "search", "number"]);
const MAX_DEPTH = 4;

type Root = Document | ShadowRoot;

function collectRoots(root: Root, depth: number, out: Root[]): void {
  out.push(root);
  if (depth >= MAX_DEPTH) return;
  for (const el of Array.from(root.querySelectorAll("*"))) {
    if (el.shadowRoot) collectRoots(el.shadowRoot, depth + 1, out);
    if (el instanceof HTMLIFrameElement) {
      try {
        const inner = el.contentDocument; // null for cross-origin frames
        if (inner) collectRoots(inner, depth + 1, out);
      } catch {
        /* cross-origin frame: skip */
      }
    }
  }
}

/** All form controls in document order, walking open shadow roots and same-origin iframes. */
export function collectTargets(doc: Document): { controls: Control[]; groups: HTMLElement[] } {
  const roots: Root[] = [];
  collectRoots(doc, 0, roots);
  const controls: Control[] = [];
  const groups: HTMLElement[] = [];
  for (const root of roots) {
    controls.push(...Array.from(root.querySelectorAll<Control>("input, textarea, select")));
    for (const el of Array.from(root.querySelectorAll<HTMLElement>("fieldset, [role='radiogroup']"))) {
      if (el.querySelector("input[type='radio']")) groups.push(el);
    }
  }
  return { controls, groups };
}

function ownerWindow(el: Element): Window & typeof globalThis {
  return (el.ownerDocument.defaultView ?? window) as Window & typeof globalThis;
}

export function isVisible(el: Element): boolean {
  const view = ownerWindow(el);
  let node: Element | null = el;
  while (node) {
    if (node.hasAttribute("hidden")) return false;
    const style = view.getComputedStyle(node);
    if (style.display === "none" || style.visibility === "hidden") return false;
    const parent: Element | null = node.parentElement;
    const rootNode = node.getRootNode();
    node = parent ?? (rootNode instanceof ShadowRoot ? rootNode.host : null);
  }
  return true;
}

function kindOf(el: Control): FieldKind | null {
  if (el instanceof HTMLTextAreaElement) return "textarea";
  if (el instanceof HTMLSelectElement) return "select";
  const type = (el.getAttribute("type") ?? "").toLowerCase();
  if (NEVER_FILL_TYPES.has(type)) return null;
  if (type === "file") return "file";
  if (type === "checkbox") return "checkbox";
  if (type === "radio") return null; // radios are handled through their group
  return TEXT_INPUT_TYPES.has(type) ? "text" : null;
}

function textOf(node: Element | null | undefined): string {
  return (node?.textContent ?? "").replace(/\s+/g, " ").trim();
}

function byId(el: Element, id: string): Element | null {
  const root = el.getRootNode() as Document | ShadowRoot;
  return typeof root.getElementById === "function" ? root.getElementById(id) : null;
}

/** Visible text that names a control: labels, aria-label, aria-labelledby, a surrounding label or legend, a host's label attribute. */
export function labelTexts(el: HTMLElement): string[] {
  const texts: string[] = [];
  const labels = (el as Control).labels;
  if (labels) for (const label of Array.from(labels)) texts.push(textOf(label));
  const aria = el.getAttribute("aria-label");
  if (aria) texts.push(aria);
  for (const id of (el.getAttribute("aria-labelledby") ?? "").split(/\s+/).filter(Boolean)) texts.push(textOf(byId(el, id)));
  const wrapping = el.closest("label");
  if (wrapping) texts.push(textOf(wrapping));
  if (el instanceof HTMLFieldSetElement) texts.push(textOf(el.querySelector("legend")));
  const root = el.getRootNode();
  if (root instanceof ShadowRoot) {
    const host = root.host;
    const hostLabel = host.getAttribute("label") ?? host.getAttribute("aria-label");
    if (hostLabel) texts.push(hostLabel);
  }
  return texts.filter((t) => t !== "");
}

function attributeTexts(el: HTMLElement): string[] {
  return [el.getAttribute("name"), el.id, el.getAttribute("placeholder"), el.getAttribute("data-automation-id"), el.getAttribute("data-ui")].filter(
    (v): v is string => !!v,
  );
}

/** Text used for the sensitivity check: everything that names the control, plus the nearest legend. */
export function sensitivityTexts(el: HTMLElement): string[] {
  const texts = [...labelTexts(el), ...attributeTexts(el)];
  const fieldset = el.closest("fieldset");
  if (fieldset) texts.push(textOf(fieldset.querySelector("legend")));
  return texts;
}

export function looksSensitive(el: HTMLElement): boolean {
  return sensitivityTexts(el).some((text) => isSensitiveText(text));
}

function squash(text: string): string {
  return text.toLowerCase().replace(/[^a-z0-9]/g, "");
}

/** Score one target for one field: selector 1.0, name or id 0.8, autocomplete 0.8, label 0.7, placeholder 0.5. */
export function scoreTarget(target: Target, field: FieldMapping): number {
  const excluded = [...labelTexts(target), ...attributeTexts(target)].map(normalise);
  for (const word of field.exclude ?? []) {
    const needle = normalise(word);
    if (needle && excluded.some((text) => text.includes(needle))) return 0;
  }
  let score = 0;
  for (const selector of field.selectors) {
    try {
      if (target.matches(selector)) score = Math.max(score, 1);
    } catch {
      /* a bad selector never matches */
    }
  }
  const names = field.names.map(squash);
  if ([target.getAttribute("name"), target.id].some((value) => value && names.includes(squash(value)))) score = Math.max(score, 0.8);
  const autocomplete = (target.getAttribute("autocomplete") ?? "").toLowerCase().split(/\s+/).pop() ?? "";
  if (autocomplete && (field.autocomplete ?? []).includes(autocomplete)) score = Math.max(score, 0.8);
  const labelHit = [...labelTexts(target)].some((text) => field.labels.some((label) => containsPhrase(text, label)));
  if (labelHit) score = Math.max(score, 0.7);
  const placeholder = target.getAttribute("placeholder");
  if (placeholder && field.labels.some((label) => containsPhrase(placeholder, label))) score = Math.max(score, 0.5);
  return score;
}

function usable(el: Control): boolean {
  if (el.disabled) return false;
  if ("readOnly" in el && el.readOnly) return false;
  return true;
}

/**
 * Pick the best element for each field. Scores below the field's minScore (default 0.6) never resolve, an element is
 * claimed once, and ties go to document order. Sensitive controls are excluded before scoring.
 */
export function resolveFields(doc: Document, mapping: AtsMapping): ResolveResult {
  const { controls, groups } = collectTargets(doc);
  const sensitive: Target[] = [];
  const candidates: { kind: FieldKind; target: Target; order: number }[] = [];
  controls.forEach((el, order) => {
    const kind = kindOf(el);
    if (kind === null) return;
    if (looksSensitive(el)) {
      sensitive.push(el);
      return;
    }
    if (!usable(el)) return;
    if (kind !== "file" && !isVisible(el)) return;
    candidates.push({ kind, target: el, order });
  });
  groups.forEach((group, index) => {
    if (looksSensitive(group)) {
      sensitive.push(group);
      return;
    }
    if (isVisible(group)) candidates.push({ kind: "radio", target: group, order: controls.length + index });
  });

  const scored: { fieldIndex: number; field: FieldMapping; target: Target; order: number; score: number }[] = [];
  mapping.fields.forEach((field, fieldIndex) => {
    const minScore = field.minScore ?? 0.6;
    for (const candidate of candidates) {
      if (candidate.kind !== field.kind) continue;
      const score = scoreTarget(candidate.target, field);
      if (score >= minScore) scored.push({ fieldIndex, field, target: candidate.target, order: candidate.order, score });
    }
  });
  scored.sort((a, b) => b.score - a.score || a.order - b.order || a.fieldIndex - b.fieldIndex);

  const claimedTargets = new Set<Target>();
  const claimedFields = new Set<number>();
  const resolved: Resolution[] = [];
  for (const entry of scored) {
    if (claimedTargets.has(entry.target) || claimedFields.has(entry.fieldIndex)) continue;
    claimedTargets.add(entry.target);
    claimedFields.add(entry.fieldIndex);
    resolved.push({ field: entry.field, target: entry.target, score: entry.score });
  }
  resolved.sort((a, b) => mapping.fields.indexOf(a.field) - mapping.fields.indexOf(b.field));
  const unresolved = mapping.fields.filter((_, index) => !claimedFields.has(index));
  return { resolved, unresolved, sensitive };
}
