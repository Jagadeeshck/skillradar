import { File, Paths } from "expo-file-system";
import * as Sharing from "expo-sharing";
import { resolveApiBaseUrl } from "./config";
import { MIME_TYPES } from "./documents";
import { supabase } from "./supabase";

/**
 * Downloads a generated document with the access token in the Authorization header (never in the URL),
 * opens the share sheet, then deletes the cached copy because it contains personal data.
 */
export async function downloadAndShare(path: string, fileName: string, format: "docx" | "pdf"): Promise<"shared" | "unavailable"> {
  const token = (await supabase.auth.getSession()).data.session?.access_token;
  if (!token) throw new Error("not signed in");
  const target = new File(Paths.cache, fileName);
  try {
    const file = await File.downloadFileAsync(`${resolveApiBaseUrl()}${path}`, target, {
      headers: { Authorization: `Bearer ${token}` },
      idempotent: true,
    });
    if (!(await Sharing.isAvailableAsync())) return "unavailable";
    await Sharing.shareAsync(file.uri, { mimeType: MIME_TYPES[format], dialogTitle: fileName });
    return "shared";
  } finally {
    try {
      if (target.exists) target.delete();
    } catch {
      // The system clears the cache directory anyway.
    }
  }
}
