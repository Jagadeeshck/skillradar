// Remote OK requires a followed link back without noreferrer; other sources keep the stricter default.
export function attributionRel(url: string): string {
  try {
    const host = new URL(url).hostname;
    if (host === "remoteok.com" || host.endsWith(".remoteok.com")) return "noopener";
  } catch {
    // fall through to the strict default
  }
  return "noopener noreferrer";
}
