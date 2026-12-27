import { readFileSync } from "node:fs";
import path from "node:path";
import { fillForm } from "../src/engine/fill";
import type { AtsMapping, FillPack, FillReport } from "../src/types";

export const PACK: FillPack = {
  profile: {
    first_name: "Alex",
    last_name: "Example",
    full_name: "Alex Example",
    email: "alex.example@example.test",
    phone: "07700 900123",
    city: "Leeds",
    country: "UK",
    links: ["https://www.linkedin.com/in/alex-example", "https://github.com/alex-example", "https://alex.example.test"],
  },
  answers: [
    { key: "right_to_work", label: "Right to work", answer: "Yes" },
    { key: "requires_sponsorship", label: "Requires sponsorship", answer: "No" },
    { key: "notice_period", label: "Notice period", answer: "1 month" },
    { key: "earliest_start", label: "Earliest start", answer: "Immediately" },
    { key: "salary_expectation", label: "Salary expectation", answer: "60000 GBP" },
    { key: "current_employer", label: "Current employer", answer: "Acme Ltd" },
    { key: "why_this_role", label: "Why this role", answer: "I enjoy building reliable APIs." },
  ],
  cover_letter: "Dear hiring team, I would like to apply for this role.",
  cv: { filename: "skillradar-cv-1.pdf", mime: "application/pdf", base64: "JVBERi0xLjQK" },
};

export const FIXTURE_ROOT = path.join(__dirname, "fixtures");

/** Loads a fixture into the jsdom document. `template[data-shadow]` blocks become open shadow roots on their parent. */
export function loadFixture(ats: string, name: string): void {
  const html = readFileSync(path.join(FIXTURE_ROOT, ats, `${name}.html`), "utf8");
  const body = /<body>([\s\S]*)<\/body>/.exec(html)?.[1] ?? html;
  document.body.innerHTML = body;
  for (const template of Array.from(document.querySelectorAll<HTMLTemplateElement>("template[data-shadow]"))) {
    const host = template.parentElement!;
    host.attachShadow({ mode: "open" }).append(template.content.cloneNode(true));
    template.remove();
  }
}

export function allElements(root: ParentNode = document): Element[] {
  const out: Element[] = [];
  for (const el of Array.from(root.querySelectorAll("*"))) {
    out.push(el);
    if (el.shadowRoot) out.push(...allElements(el.shadowRoot));
  }
  return out;
}

export function filledKeyOf(el: Element): string | null {
  const own = el.getAttribute("data-expect");
  if (own) return own;
  const group = el.closest("fieldset[data-expect]");
  return group?.getAttribute("data-expect") ?? null;
}

/** Whether a control holds a value the extension could have written. */
export function hasValue(el: Element): boolean {
  if (el instanceof HTMLInputElement) {
    if (el.type === "checkbox" || el.type === "radio") return el.checked;
    if (el.type === "file") return (el.files?.length ?? 0) > 0;
    return el.value !== "";
  }
  if (el instanceof HTMLSelectElement) return el.value !== "";
  if (el instanceof HTMLTextAreaElement) return el.value !== "";
  return false;
}

export function fillFixture(mapping: AtsMapping, pack: FillPack = PACK): FillReport {
  return fillForm(document, mapping, pack);
}

export function expectedKeys(): string[] {
  const keys = new Set<string>();
  for (const el of allElements()) {
    const key = el.getAttribute("data-expect");
    if (key) keys.add(key);
  }
  return [...keys].sort();
}
