import type { AtsMapping, FillPack, FillReport } from "../types";
import { labelTexts, resolveFields, type Target } from "./resolve";
import { normalise } from "./sensitive";

/**
 * Fills a form from an approved pack. It only sets values and dispatches input and change events. It never activates
 * a control, never submits a form and never touches submit buttons, sensitive fields or fields that already have a value.
 */

const HIGHLIGHT = "2px solid #0ea5e9";

/** True when the pack holds a suggested answer for `key` that the user has not approved or edited yet. */
export function awaitingApproval(key: string, pack: FillPack): boolean {
  const answer = pack.answers.find((a) => a.key === key);
  return Boolean(answer?.suggested && !answer.approved && answer.answer?.trim());
}
export function valueFor(key: string, pack: FillPack): string | null {
  const p = pack.profile;
  const links = p.links ?? [];
  const find = (needle: string) => links.find((link) => link.toLowerCase().includes(needle)) ?? null;
  const location = [p.city, p.country].filter(Boolean).join(", ");
  const direct: Record<string, string | null | undefined> = {
    first_name: p.first_name,
    last_name: p.last_name,
    full_name: p.full_name,
    email: p.email,
    email_confirm: p.email,
    phone: p.phone,
    city: p.city ?? (location || null),
    country: p.country,
    linkedin: find("linkedin.com"),
    github: find("github.com"),
    website: links.find((link) => !/linkedin\.com|github\.com/i.test(link)) ?? null,
    cover_letter: pack.cover_letter,
  };
  if (key in direct) return direct[key]?.trim() ? direct[key]!.trim() : null;
  const answer = pack.answers.find((a) => a.key === key)?.answer;
  return answer?.trim() ? answer.trim() : null;
}

function nativeSet(el: HTMLInputElement | HTMLTextAreaElement | HTMLSelectElement, prop: "value" | "checked", value: string | boolean): void {
  const view = (el.ownerDocument.defaultView ?? window) as Window & typeof globalThis;
  const proto =
    el instanceof view.HTMLTextAreaElement
      ? view.HTMLTextAreaElement.prototype
      : el instanceof view.HTMLSelectElement
        ? view.HTMLSelectElement.prototype
        : view.HTMLInputElement.prototype;
  const setter = Object.getOwnPropertyDescriptor(proto, prop)?.set;
  if (setter) setter.call(el, value);
  else (el as unknown as Record<string, unknown>)[prop] = value;
}

function notify(el: Element): void {
  const view = (el.ownerDocument.defaultView ?? window) as Window & typeof globalThis;
  el.dispatchEvent(new view.Event("input", { bubbles: true, composed: true }));
  el.dispatchEvent(new view.Event("change", { bubbles: true, composed: true }));
}

function highlight(el: HTMLElement): void {
  el.style.outline = HIGHLIGHT;
  el.style.outlineOffset = "1px";
}

/** Best option for a wanted value: exact text or value, then the answer starting with the option, then an option containing the answer. */
export function pickOption<T extends { text: string; value: string }>(options: T[], wanted: string): T | null {
  const want = normalise(wanted);
  if (!want) return null;
  const usable = options.filter((o) => o.value !== "" && normalise(o.text) !== "");
  const exact = usable.find((o) => normalise(o.text) === want || normalise(o.value) === want);
  if (exact) return exact;
  const starts = usable.filter((o) => `${want} `.startsWith(`${normalise(o.text)} `));
  if (starts.length === 1) return starts[0];
  const within = usable.filter((o) => ` ${normalise(o.text)} `.includes(` ${want} `));
  return within.length === 1 ? within[0] : null;
}

function fillSelect(el: HTMLSelectElement, wanted: string): "filled" | "no_option" | "has_value" {
  if (el.value !== "") return "has_value";
  const options = Array.from(el.options).map((o) => ({ option: o, text: o.text, value: o.value }));
  const picked = pickOption(options, wanted);
  if (!picked) return "no_option";
  nativeSet(el, "value", picked.value);
  notify(el);
  return "filled";
}

function fillRadioGroup(group: HTMLElement, wanted: string): "filled" | "no_option" | "has_value" {
  const radios = Array.from(group.querySelectorAll<HTMLInputElement>("input[type='radio']")).filter((r) => !r.disabled);
  if (radios.some((r) => r.checked)) return "has_value";
  const options = radios.map((radio) => ({ radio, text: labelTexts(radio)[0] ?? radio.value, value: radio.value || "on" }));
  const picked = pickOption(options, wanted);
  if (!picked) return "no_option";
  nativeSet(picked.radio, "checked", true);
  notify(picked.radio);
  return "filled";
}

function base64ToBytes(base64: string): Uint8Array {
  const raw = atob(base64);
  const bytes = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i++) bytes[i] = raw.charCodeAt(i);
  return bytes;
}

function attachFile(el: HTMLInputElement, cv: NonNullable<FillPack["cv"]>): boolean {
  try {
    if (el.files && el.files.length > 0) return false;
    const view = (el.ownerDocument.defaultView ?? window) as Window & typeof globalThis;
    const transfer = new view.DataTransfer();
    transfer.items.add(new view.File([base64ToBytes(cv.base64) as BlobPart], cv.filename, { type: cv.mime }));
    el.files = transfer.files;
    notify(el);
    return !!el.files && el.files.length === 1;
  } catch {
    return false;
  }
}

function fillTarget(target: Target, kind: string, value: string): "filled" | "no_option" | "has_value" {
  if (kind === "select") return fillSelect(target as HTMLSelectElement, value);
  if (kind === "radio") return fillRadioGroup(target, value);
  if (kind === "checkbox") {
    const box = target as HTMLInputElement;
    if (box.checked || !/^(yes|true|y)$/i.test(value)) return "no_option";
    nativeSet(box, "checked", true);
    notify(box);
    return "filled";
  }
  const el = target as HTMLInputElement | HTMLTextAreaElement;
  if (el.value.trim() !== "") return "has_value";
  nativeSet(el, "value", value);
  notify(el);
  return "filled";
}

export function fillForm(doc: Document, mapping: AtsMapping, pack: FillPack): FillReport {
  const { resolved, unresolved } = resolveFields(doc, mapping);
  const report: FillReport = { ats: mapping.ats, filled: [], skipped: [], needs_input: [] };
  for (const { field, target } of resolved) {
    if (field.kind === "file") {
      if (!pack.cv) report.needs_input.push({ key: field.key, reason: "no_cv_in_pack" });
      else if (attachFile(target as HTMLInputElement, pack.cv)) {
        report.filled.push({ key: field.key });
        highlight(target);
      } else report.needs_input.push({ key: field.key, reason: "attach_manually" });
      continue;
    }
    if (awaitingApproval(field.key, pack)) {
      report.needs_input.push({ key: field.key, reason: "awaiting_approval" });
      continue;
    }
    const value = valueFor(field.key, pack);
    if (value === null) {
      report.needs_input.push({ key: field.key, reason: "no_value_in_pack" });
      continue;
    }
    const outcome = fillTarget(target, field.kind, value);
    if (outcome === "filled") {
      report.filled.push({ key: field.key });
      highlight(target);
    } else report.skipped.push({ key: field.key, reason: outcome });
  }
  for (const field of unresolved) {
    if (field.kind === "file" ? pack.cv : valueFor(field.key, pack) && !awaitingApproval(field.key, pack)) report.skipped.push({ key: field.key, reason: "not_found" });
  }
  return report;
}
