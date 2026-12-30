/** Brand gradient used for the initials fallback badge: indigo to cyan. */
export const BRAND_FROM = "#6366F1";
export const BRAND_TO = "#06B6D4";
const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/** Up to two capital letters from the company name. Never empty. */
export function initialsFor(name: string): string {
  const words = name
    .replace(/[^\p{L}\p{N}\s]/gu, " ")
    .split(/\s+/)
    .filter(Boolean)
    .filter((word) => !["ltd", "limited", "plc", "inc", "llc", "gmbh", "the"].includes(word.toLowerCase()));
  const first = (word: string) => Array.from(word)[0] ?? "";
  const initials = words.length > 1 ? first(words[0]) + first(words[1]) : Array.from(words[0] ?? "").slice(0, 2).join("");
  return initials.toUpperCase() || "?";
}

/** Our API serves the cached logo. The stored value is a path; the browser needs the API origin in front of it. */
export function logoSrc(logoUrl: string | null | undefined): string | null {
  if (!logoUrl) return null;
  return /^https?:\/\//.test(logoUrl) ? logoUrl : `${API_URL}${logoUrl}`;
}

function escapeXml(value: string): string {
  return value.replace(/[&<>"']/g, (char) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&apos;" })[char] ?? char);
}

/** The initials badge as an SVG data URI, for canvas-based views (Cytoscape) that cannot render React elements. */
export function initialsBadgeDataUri(name: string): string {
  const svg =
    `<svg xmlns="http://www.w3.org/2000/svg" width="128" height="128" viewBox="0 0 128 128">` +
    `<defs><linearGradient id="g" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="${BRAND_FROM}"/><stop offset="1" stop-color="${BRAND_TO}"/></linearGradient></defs>` +
    `<rect width="128" height="128" fill="url(#g)"/>` +
    `<text x="64" y="64" text-anchor="middle" dominant-baseline="central" font-family="Arial, sans-serif" font-weight="700" font-size="52" fill="#ffffff">${escapeXml(initialsFor(name))}</text></svg>`;
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
}
