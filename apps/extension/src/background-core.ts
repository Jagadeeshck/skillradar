import { ApiError, createApiClient, type FetchLike } from "@skillradar/shared";
import type { PopupMessage, Reply } from "./messages";
import { clearAuth, loadAuth, lockStorage, saveAuth, type StorageArea } from "./storage";
import type { FillReport } from "./types";

/** The slice of the chrome API the background worker uses. Tests pass a fake. */
export interface ChromeLike {
  runtime: { id: string };
  storage: { local: StorageArea };
  scripting: { executeScript(injection: { target: { tabId: number }; files: string[] }): Promise<unknown> };
  tabs: { sendMessage(tabId: number, message: unknown): Promise<unknown> };
}

export interface Sender {
  id?: string;
  tab?: unknown;
}

export interface BackgroundDeps {
  chrome: ChromeLike;
  fetch: FetchLike;
  apiBase: string;
}

const REVOKE_TIMEOUT_MS = 4000;
function toBase64(bytes: Uint8Array): string {
  let binary = "";
  for (let i = 0; i < bytes.length; i += 0x8000) binary += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  return btoa(binary);
}

function errorReply(error: unknown): Reply {
  if (error instanceof ApiError) {
    if (error.status === 401) return { ok: false, error: "unauthorized" };
    if (error.status === 404) return { ok: false, error: "not_found" };
    if (error.status === 409) return { ok: false, error: "conflict" };
    if (error.status === 429) return { ok: false, error: "rate_limited" };
    if (error.status === 400) return { ok: false, error: "invalid_code" };
  }
  return { ok: false, error: "api_error" };
}

/** Background logic. It never logs the token or any pack content. */
export function createBackground(deps: BackgroundDeps) {
  const storage = deps.chrome.storage.local;

  async function withApi<T>(use: (api: ReturnType<typeof createApiClient>) => Promise<T>): Promise<T | Reply> {
    const auth = await loadAuth(storage);
    if (!auth) return { ok: false, error: "not_connected" };
    const api = createApiClient({ baseUrl: deps.apiBase, getAccessToken: () => auth.token, fetch: deps.fetch });
    try {
      return await use(api);
    } catch (error) {
      const reply = errorReply(error);
      if (!reply.ok && reply.error === "unauthorized") await clearAuth(storage);
      return reply;
    }
  }

  /** Best effort: asks the server to revoke the stored token before it is forgotten. True only on a 2xx answer. */
  async function revokeOnServer(): Promise<boolean> {
    const auth = await loadAuth(storage);
    if (!auth) return false;
    const api = createApiClient({ baseUrl: deps.apiBase, getAccessToken: () => auth.token, fetch: deps.fetch });
    let timer: ReturnType<typeof setTimeout> | undefined;
    try {
      await Promise.race([api.revokeOwnExtensionToken(), new Promise<never>((_, reject) => { timer = setTimeout(() => reject(new Error("timeout")), REVOKE_TIMEOUT_MS); })]);
      return true;
    } catch {
      return false;
    } finally {
      clearTimeout(timer);
    }
  }
  function isReply(value: unknown): value is Reply {
    return !!value && typeof value === "object" && "ok" in value && typeof (value as { ok: unknown }).ok === "boolean" && ("error" in value || "connected" in value);
  }

  async function fill(itemId: number, tabId: number): Promise<Reply> {
    const result = await withApi(async (api) => {
      const pack = await api.getExtensionPack(itemId);
      let cv: { filename: string; mime: string; base64: string } | null = null;
      if (pack.cv.available) {
        const blob = await api.downloadExtensionCv(itemId, "pdf");
        cv = { filename: pack.cv.filename ?? "cv.pdf", mime: "application/pdf", base64: toBase64(new Uint8Array(await blob.arrayBuffer())) };
      }
      return { pack, cv };
    });
    if (isReply(result)) return result;
    try {
      await deps.chrome.scripting.executeScript({ target: { tabId }, files: ["content.js"] });
      // The fill message carries profile, answers, cover letter and CV only. It never carries the extension token.
      const response = (await deps.chrome.tabs.sendMessage(tabId, {
        type: "skillradar.fill",
        pack: { profile: result.pack.profile, answers: result.pack.answers, cover_letter: result.pack.cover_letter, cv: result.cv },
      })) as { ok?: boolean; report?: FillReport } | undefined;
      if (!response?.ok || !response.report) return { ok: false, error: "fill_failed" };
      return { ok: true, connected: true, report: response.report };
    } catch {
      return { ok: false, error: "fill_failed" };
    }
  }

  async function handle(message: PopupMessage, sender: Sender): Promise<Reply> {
    // Only the extension's own pages may talk to the worker. A content script (sender.tab) never can.
    if (sender.tab || (sender.id !== undefined && sender.id !== deps.chrome.runtime.id)) return { ok: false, error: "forbidden" };
    switch (message?.type) {
      case "state":
        return { ok: true, connected: (await loadAuth(storage)) !== null };
      case "pair": {
        if (typeof message.code !== "string" || message.code.trim() === "") return { ok: false, error: "bad_request" };
        try {
          const api = createApiClient({ baseUrl: deps.apiBase, fetch: deps.fetch });
          const paired = await api.pairExtension({ code: message.code.trim(), name: "Chrome extension" });
          await saveAuth(storage, { token: paired.token, expires_at: paired.expires_at });
          return { ok: true, connected: true };
        } catch (error) {
          return errorReply(error);
        }
      }
      case "list": {
        const result = await withApi((api) => api.listExtensionPacks());
        return Array.isArray(result) ? { ok: true, connected: true, packs: result } : (result as Reply);
      }
      case "fill":
        if (!Number.isInteger(message.itemId) || !Number.isInteger(message.tabId)) return { ok: false, error: "bad_request" };
        return fill(message.itemId, message.tabId);
      case "applied": {
        // Reported only from the explicit confirm button in the popup.
        if (message.confirm !== true) return { ok: false, error: "confirmation_required" };
        if (!Number.isInteger(message.itemId)) return { ok: false, error: "bad_request" };
        const result = await withApi((api) => api.markExtensionPackApplied(message.itemId));
        return isReply(result) ? result : { ok: true, connected: true };
      }
      case "disconnect": {
        const revoked = await revokeOnServer();
        await clearAuth(storage);
        return { ok: true, connected: false, revoked };
      }
      default:
        return { ok: false, error: "bad_request" };
    }
  }

  return { handle, init: () => lockStorage(storage) };
}
