import type { AtsMapping } from "../types";
import ashby from "./ashby.json";
import generic from "./generic.json";
import greenhouse from "./greenhouse.json";
import lever from "./lever.json";
import oracle from "./oracle.json";
import smartrecruiters from "./smartrecruiters.json";
import { validateMapping } from "./validate";
import workable from "./workable.json";
import workday from "./workday.json";

/** Every mapping is validated when this module loads, so a malformed file fails the build tests and the content script early. */
export const MAPPINGS: AtsMapping[] = [greenhouse, lever, ashby, smartrecruiters, workable, workday, oracle].map(validateMapping);
export const GENERIC_MAPPING: AtsMapping = validateMapping(generic);

export function hostMatches(pattern: string, host: string): boolean {
  const h = host.toLowerCase().replace(/\.$/, "");
  return pattern.startsWith("*.") ? h.endsWith(pattern.slice(1)) && h.length > pattern.length - 1 : h === pattern;
}

/** The mapping for a page host, or null when the host is not a supported ATS. */
export function mappingForHost(host: string): AtsMapping | null {
  return MAPPINGS.find((mapping) => mapping.hosts.some((pattern) => hostMatches(pattern, host))) ?? null;
}

export function atsForUrl(url: string | undefined): string | null {
  if (!url) return null;
  try {
    const parsed = new URL(url);
    return parsed.protocol === "https:" || parsed.protocol === "http:" ? (mappingForHost(parsed.hostname)?.ats ?? null) : null;
  } catch {
    return null;
  }
}
