import { fillForm } from "./engine/fill";
import { GENERIC_MAPPING, mappingForHost } from "./mappings";
import type { FillPack, FillReport } from "./types";

export interface FillMessage {
  type: "skillradar.fill";
  pack: FillPack;
}

const PANEL_ID = "skillradar-fill-report";

function list(doc: Document, title: string, rows: string[]): HTMLElement | null {
  if (rows.length === 0) return null;
  const section = doc.createElement("div");
  const heading = doc.createElement("strong");
  heading.textContent = `${title} (${rows.length})`;
  const body = doc.createElement("div");
  body.textContent = rows.join(", ");
  section.append(heading, body);
  return section;
}

/** A small overlay with the report. The user closes it with its own button; nothing on the page is activated. */
export function showReport(doc: Document, report: FillReport): void {
  doc.getElementById(PANEL_ID)?.remove();
  const panel = doc.createElement("div");
  panel.id = PANEL_ID;
  panel.setAttribute("role", "status");
  panel.style.cssText =
    "position:fixed;top:12px;right:12px;z-index:2147483647;max-width:320px;padding:12px;background:#0f172a;color:#f8fafc;font:13px/1.4 system-ui,sans-serif;border-radius:8px;box-shadow:0 4px 16px rgba(0,0,0,.35)";
  const title = doc.createElement("div");
  title.textContent = "SkillRadar filled this form. Review every field, then submit it yourself.";
  title.style.fontWeight = "600";
  panel.append(title);
  for (const section of [
    list(doc, "Filled", report.filled.map((f) => f.key)),
    list(doc, "Needs your input", report.needs_input.map((f) => `${f.key} (${f.reason})`)),
    list(doc, "Skipped", report.skipped.map((f) => `${f.key} (${f.reason})`)),
  ]) {
    if (section) {
      section.style.marginTop = "6px";
      panel.append(section);
    }
  }
  const close = doc.createElement("button");
  close.type = "button";
  close.textContent = "Close";
  close.style.marginTop = "8px";
  close.addEventListener("click", () => panel.remove());
  panel.append(close);
  doc.body.append(panel);
}

export function runFill(doc: Document, host: string, message: FillMessage): FillReport {
  const mapping = mappingForHost(host) ?? GENERIC_MAPPING;
  const report = fillForm(doc, mapping, message.pack);
  showReport(doc, report);
  return report;
}

function isFillMessage(value: unknown): value is FillMessage {
  return !!value && typeof value === "object" && (value as { type?: unknown }).type === "skillradar.fill" && typeof (value as { pack?: unknown }).pack === "object";
}

const flag = "__skillradarContentLoaded";
const scope = globalThis as unknown as Record<string, unknown>;
if (typeof chrome !== "undefined" && chrome.runtime?.onMessage && !scope[flag]) {
  scope[flag] = true;
  chrome.runtime.onMessage.addListener((message: unknown, sender, sendResponse) => {
    if (sender.id !== chrome.runtime.id || !isFillMessage(message)) return false;
    sendResponse({ ok: true, report: runFill(document, location.hostname, message) });
    return false;
  });
}
