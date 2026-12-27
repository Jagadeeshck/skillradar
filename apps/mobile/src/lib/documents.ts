/** Longest mailto URL we try to open. Mail clients and OS limits reject much longer ones. */
export const MAILTO_MAX_LENGTH = 1900;

/** Lower-case ASCII slug for file names, never empty. */
export function fileSlug(text: string): string {
  const slug = text
    .replace(/[łŁ]/g, "l")
    .replace(/[øØ]/g, "o")
    .replace(/[đĐ]/g, "d")
    .replace(/ß/g, "ss")
    .normalize("NFKD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "")
    .slice(0, 60)
    .replace(/-+$/g, "");
  return slug || "document";
}

export function downloadFileName(title: string, format: "docx" | "pdf"): string {
  return `${fileSlug(title)}.${format}`;
}

export const MIME_TYPES = {
  docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  pdf: "application/pdf",
} as const;

/**
 * Builds a mailto URL. The body is cut (with an ellipsis) until the encoded URL fits MAILTO_MAX_LENGTH,
 * so the mail client still opens. The full text stays available through Copy.
 */
export function buildMailto(subject: string, body: string, to = "", maxLength = MAILTO_MAX_LENGTH): string {
  const prefix = `mailto:${encodeURIComponent(to)}?subject=${encodeURIComponent(subject)}&body=`;
  if (prefix.length + encodeURIComponent(body).length <= maxLength) return prefix + encodeURIComponent(body);
  const chars = Array.from(body);
  let low = 0;
  let high = chars.length;
  while (low < high) {
    const mid = Math.ceil((low + high) / 2);
    const candidate = `${chars.slice(0, mid).join("").trimEnd()}…`;
    if (prefix.length + encodeURIComponent(candidate).length <= maxLength) low = mid;
    else high = mid - 1;
  }
  return prefix + encodeURIComponent(`${chars.slice(0, low).join("").trimEnd()}…`);
}
