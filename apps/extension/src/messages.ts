import type { ExtensionPackSummary } from "@skillradar/shared";
import type { FillReport } from "./types";

/** Messages from the popup to the background worker. Only the background talks to the API. */
export type PopupMessage =
  | { type: "state" }
  | { type: "pair"; code: string }
  | { type: "list" }
  | { type: "fill"; itemId: number; tabId: number }
  | { type: "applied"; itemId: number; confirm: true }
  | { type: "disconnect" };

export type Reply =
  | { ok: true; connected: boolean; revoked?: boolean; packs?: ExtensionPackSummary[]; report?: FillReport }
  | { ok: false; error: "not_connected" | "unauthorized" | "forbidden" | "bad_request" | "confirmation_required" | "invalid_code" | "rate_limited" | "not_found" | "conflict" | "api_error" | "fill_failed" };
