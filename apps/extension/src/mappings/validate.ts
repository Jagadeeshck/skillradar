import type { AtsMapping, FieldKind } from "../types";
import { SENSITIVE_PHRASES, isSensitiveText } from "../engine/sensitive";

export const ATS_NAMES = ["greenhouse", "lever", "ashby", "smartrecruiters", "workable", "workday", "oracle", "generic"] as const;
export const FIELD_KINDS: FieldKind[] = ["text", "textarea", "select", "checkbox", "radio", "file"];
/** Keys a mapping may fill. Anything else, in particular a sensitive field, is rejected. */
export const FIELD_KEYS = [
  "first_name",
  "last_name",
  "full_name",
  "email",
  "email_confirm",
  "phone",
  "city",
  "country",
  "linkedin",
  "github",
  "website",
  "cover_letter",
  "resume",
  "right_to_work",
  "requires_sponsorship",
  "notice_period",
  "earliest_start",
  "salary_expectation",
  "relocation",
  "years_experience",
  "current_title",
  "current_employer",
  "why_this_role",
  "key_skills_for_role",
] as const;

export class MappingError extends Error {
  readonly problems: string[];
  constructor(ats: string, problems: string[]) {
    super(`Invalid mapping ${ats}: ${problems.join("; ")}`);
    this.name = "MappingError";
    this.problems = problems;
  }
}

const HOST_PATTERN = /^(\*\.)?[a-z0-9]([a-z0-9.-]*[a-z0-9])?$/;
const UNSAFE_SELECTOR = /submit|button|\[type\s*=\s*["']?(image|reset|password)/i;

function isStringArray(value: unknown): value is string[] {
  return Array.isArray(value) && value.every((item) => typeof item === "string" && item.trim() !== "");
}

function selectorParses(selector: string): boolean {
  if (typeof document === "undefined") return true;
  try {
    document.createElement("div").matches(selector);
    return true;
  } catch {
    return false;
  }
}

/** Hand-written validator (plan D5). Returns the mapping when valid and throws MappingError listing every problem otherwise. */
export function validateMapping(value: unknown): AtsMapping {
  const problems: string[] = [];
  const obj = (value && typeof value === "object" ? value : {}) as Record<string, unknown>;
  const ats = typeof obj.ats === "string" ? obj.ats : "";
  if (!(ATS_NAMES as readonly string[]).includes(ats)) problems.push(`ats must be one of ${ATS_NAMES.join(", ")}`);
  if (obj.version !== 1) problems.push("version must be 1");
  if (!isStringArray(obj.hosts)) problems.push("hosts must be an array of strings");
  else {
    if (ats !== "generic" && obj.hosts.length === 0) problems.push("hosts must not be empty");
    for (const host of obj.hosts) if (!HOST_PATTERN.test(host)) problems.push(`bad host pattern ${host}`);
  }
  if (!Array.isArray(obj.fields) || obj.fields.length === 0) problems.push("fields must be a non-empty array");
  else {
    const seen = new Set<string>();
    obj.fields.forEach((raw, index) => {
      const field = (raw && typeof raw === "object" ? raw : {}) as Record<string, unknown>;
      const where = `fields[${index}]`;
      const key = typeof field.key === "string" ? field.key : "";
      if (!(FIELD_KEYS as readonly string[]).includes(key)) problems.push(`${where}.key "${key}" is not a fillable key`);
      if (seen.has(key)) problems.push(`${where}.key "${key}" is duplicated`);
      seen.add(key);
      if (!FIELD_KINDS.includes(field.kind as FieldKind)) problems.push(`${where}.kind is invalid`);
      for (const name of ["selectors", "labels", "names"] as const) {
        if (!isStringArray(field[name])) problems.push(`${where}.${name} must be an array of non-empty strings`);
      }
      for (const name of ["autocomplete", "exclude"] as const) {
        if (field[name] !== undefined && !isStringArray(field[name])) problems.push(`${where}.${name} must be an array of non-empty strings`);
      }
      if (isStringArray(field.selectors)) {
        for (const selector of field.selectors) {
          if (UNSAFE_SELECTOR.test(selector)) problems.push(`${where}.selectors "${selector}" targets a submit or button control`);
          else if (!selectorParses(selector)) problems.push(`${where}.selectors "${selector}" is not a valid selector`);
        }
      }
      const identifiers = [field.selectors, field.labels, field.names, field.autocomplete].filter(Array.isArray).flat() as string[];
      if (identifiers.length === 0) problems.push(`${where} has no selector, label, name or autocomplete`);
      if (isStringArray(field.labels) && field.labels.some((label) => isSensitiveText(label))) {
        problems.push(`${where}.labels target a sensitive field (${SENSITIVE_PHRASES.slice(0, 4).join(", ")}, ...)`);
      }
      if (field.minScore !== undefined && !(typeof field.minScore === "number" && field.minScore > 0 && field.minScore <= 1)) {
        problems.push(`${where}.minScore must be a number above 0 and at most 1`);
      }
    });
  }
  if (problems.length > 0) throw new MappingError(ats || "(unknown)", problems);
  return value as AtsMapping;
}
