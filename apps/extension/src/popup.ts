import { atsForUrl } from "./mappings";
import type { PopupMessage, Reply } from "./messages";

const $ = <T extends HTMLElement>(id: string) => document.getElementById(id) as T;

const ERRORS: Record<string, string> = {
  not_connected: "Not connected. Paste a pairing code.",
  unauthorized: "The connection expired or was revoked. Pair again.",
  invalid_code: "That code is not valid or has expired.",
  rate_limited: "Too many attempts. Wait a minute.",
  not_found: "That application is no longer approved.",
  conflict: "That application cannot be marked as submitted.",
  fill_failed: "Could not fill this page. Open the application form tab and try again.",
  forbidden: "Not allowed.",
  bad_request: "Enter a code.",
  confirmation_required: "Confirm first.",
  api_error: "SkillRadar could not be reached.",
};

function send(message: PopupMessage): Promise<Reply> {
  return chrome.runtime.sendMessage(message) as Promise<Reply>;
}

function say(text: string): void {
  $("status").textContent = text;
}

function show(connected: boolean): void {
  $("pair").hidden = connected;
  $("connected").hidden = !connected;
}

async function activeTab(): Promise<chrome.tabs.Tab | undefined> {
  return (await chrome.tabs.query({ active: true, currentWindow: true }))[0];
}

async function refresh(): Promise<void> {
  const state = await send({ type: "state" });
  if (!state.ok || !state.connected) return show(false);
  const list = await send({ type: "list" });
  if (!list.ok) {
    show(list.error !== "unauthorized" && list.error !== "not_connected");
    return say(ERRORS[list.error] ?? "");
  }
  show(true);
  const select = $<HTMLSelectElement>("pack");
  select.replaceChildren();
  for (const pack of list.packs ?? []) {
    const option = document.createElement("option");
    option.value = String(pack.id);
    option.textContent = `${pack.job.title}${pack.job.company ? `, ${pack.job.company}` : ""}`;
    select.append(option);
  }
  const empty = (list.packs ?? []).length === 0;
  $<HTMLButtonElement>("fill").disabled = empty;
  $<HTMLButtonElement>("applied").disabled = empty;
  say(empty ? "No approved applications. Approve one in SkillRadar first." : "");
  const ats = atsForUrl((await activeTab())?.url);
  $("hint").textContent = ats ? `This page looks like ${ats}. Supported.` : "This page is not a known application site. A generic fill will be tried.";
}

function selectedItem(): number {
  return Number($<HTMLSelectElement>("pack").value);
}

$("pair-button").addEventListener("click", async () => {
  const reply = await send({ type: "pair", code: $<HTMLInputElement>("code").value });
  $<HTMLInputElement>("code").value = "";
  if (!reply.ok) return say(ERRORS[reply.error] ?? "");
  say("");
  await refresh();
});

$("fill").addEventListener("click", async () => {
  const tab = await activeTab();
  if (tab?.id === undefined) return say(ERRORS.fill_failed);
  say("Filling...");
  const reply = await send({ type: "fill", itemId: selectedItem(), tabId: tab.id });
  if (!reply.ok) return say(ERRORS[reply.error] ?? "");
  const report = reply.report;
  say(report ? `Filled ${report.filled.length}, needs your input ${report.needs_input.length}, skipped ${report.skipped.length}. Review the page.` : "Done.");
});

$("applied").addEventListener("click", () => {
  $("confirm").hidden = false;
});
$("confirm-no").addEventListener("click", () => {
  $("confirm").hidden = true;
});
$("confirm-yes").addEventListener("click", async () => {
  $("confirm").hidden = true;
  const reply = await send({ type: "applied", itemId: selectedItem(), confirm: true });
  if (!reply.ok) return say(ERRORS[reply.error] ?? "");
  say("Marked as submitted in SkillRadar.");
  await refresh();
});

$("disconnect").addEventListener("click", async () => {
  const reply = await send({ type: "disconnect" });
  say(reply.ok && reply.revoked ? "Disconnected and revoked on the server." : "Disconnected here. Revoke the token in SkillRadar settings to end access on the server.");
  show(false);
});

void refresh();
