import { describe, expect, it, vi } from "vitest";
import { createBackground, type ChromeLike } from "../src/background-core";
import { STORAGE_KEY } from "../src/storage";

const API = "http://api.test";
const TOKEN = "skx_" + "A".repeat(43);
const future = () => new Date(Date.now() + 86_400_000).toISOString();

const PACK_JSON = {
  id: 7,
  profile: { first_name: "Alex", last_name: "Example", full_name: "Alex Example", email: "alex.example@example.test", phone: null, city: "Leeds", country: "UK", links: [] },
  answers: [{ key: "right_to_work", label: "Right to work", answer: "Yes" }],
  cover_letter: "Dear team",
  job: { title: "Backend Engineer", company: "Acme", apply_url: "https://boards.greenhouse.io/acme/jobs/1", ats: "greenhouse" },
  cv: { available: true, filename: "skillradar-cv-7.pdf", formats: ["pdf", "docx"] },
};

function setup(options: { token?: boolean; respond?: (url: string, init: RequestInit) => Response | Promise<Response> } = {}) {
  const store = new Map<string, unknown>();
  if (options.token) store.set(STORAGE_KEY, { token: TOKEN, expires_at: future() });
  const calls: string[] = [];
  const order: string[] = [];
  const area = {
    get: vi.fn(async (key: string) => (store.has(key) ? { [key]: store.get(key) } : {})),
    set: vi.fn(async (items: Record<string, unknown>) => {
      order.push("set");
      for (const [k, v] of Object.entries(items)) store.set(k, v);
    }),
    remove: vi.fn(async (key: string) => void store.delete(key)),
    setAccessLevel: vi.fn(async () => void order.push("setAccessLevel")),
  };
  const sendMessage = vi.fn(async () => ({ ok: true, report: { ats: "greenhouse", filled: [{ key: "email" }], skipped: [], needs_input: [] } }));
  const executeScript = vi.fn(async () => []);
  const chromeFake: ChromeLike = { runtime: { id: "ext-id" }, storage: { local: area }, scripting: { executeScript }, tabs: { sendMessage } };
  const requests: { url: string; init: RequestInit }[] = [];
  const fetchFake = vi.fn(async (url: string, init: RequestInit = {}) => {
    requests.push({ url, init });
    calls.push(`${init.method ?? "GET"} ${url.replace(API, "")}`);
    if (options.respond) return options.respond(url, init);
    if (url.endsWith("/extension/pair")) return json({ token: TOKEN, expires_at: future() });
    if (url.endsWith("/extension/packs")) return json([]);
    if (url.endsWith("/cv?format=pdf")) return new Response(new Uint8Array([37, 80, 68, 70]), { status: 200 });
    if (/\/extension\/packs\/\d+$/.test(url)) return json(PACK_JSON);
    if (url.endsWith("/applied")) return json({ id: 7, status: "applied" });
    return json({}, 404);
  });
  const background = createBackground({ chrome: chromeFake, fetch: fetchFake, apiBase: API });
  return { background, store, calls, order, area, sendMessage, executeScript, requests, fetchFake };
}

const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
const popup = { id: "ext-id" };

describe("pairing", () => {
  it("stores the token with TRUSTED_CONTEXTS access and sends no credential", async () => {
    const t = setup();
    expect(await t.background.handle({ type: "pair", code: " abcdefghjk " }, popup)).toEqual({ ok: true, connected: true });
    expect(t.area.setAccessLevel).toHaveBeenCalledWith({ accessLevel: "TRUSTED_CONTEXTS" });
    expect(t.order).toEqual(["setAccessLevel", "set"]);
    expect((t.store.get(STORAGE_KEY) as { token: string }).token).toBe(TOKEN);
    expect(t.calls).toEqual(["POST /extension/pair"]);
    expect(new Headers(t.requests[0].init.headers).has("Authorization")).toBe(false);
    expect(JSON.parse(String(t.requests[0].init.body))).toEqual({ code: "abcdefghjk", name: "Chrome extension" });
    expect(await t.background.handle({ type: "state" }, popup)).toEqual({ ok: true, connected: true });
  });

  it("does not store anything for a bad code and maps the error", async () => {
    const t = setup({ respond: () => json({ detail: "invalid_pairing_code" }, 400) });
    expect(await t.background.handle({ type: "pair", code: "ZZZZZZZZZZ" }, popup)).toEqual({ ok: false, error: "invalid_code" });
    expect(t.store.size).toBe(0);
    const limited = setup({ respond: () => json({}, 429) });
    expect(await limited.background.handle({ type: "pair", code: "ZZZZZZZZZZ" }, popup)).toEqual({ ok: false, error: "rate_limited" });
  });

  it("rejects an empty code without calling the API", async () => {
    const t = setup();
    expect(await t.background.handle({ type: "pair", code: "  " }, popup)).toEqual({ ok: false, error: "bad_request" });
    expect(t.fetchFake).not.toHaveBeenCalled();
  });

  it("locks storage on init", async () => {
    const t = setup();
    await t.background.init();
    expect(t.area.setAccessLevel).toHaveBeenCalledWith({ accessLevel: "TRUSTED_CONTEXTS" });
  });
});

describe("authentication state", () => {
  it("uses the stored token as the bearer on API calls", async () => {
    const t = setup({ token: true });
    await t.background.handle({ type: "list" }, popup);
    expect(new Headers(t.requests[0].init.headers).get("Authorization")).toBe(`Bearer ${TOKEN}`);
  });

  it("a 401 clears the stored token", async () => {
    const t = setup({ token: true, respond: () => json({ detail: "Not authenticated" }, 401) });
    expect(await t.background.handle({ type: "list" }, popup)).toEqual({ ok: false, error: "unauthorized" });
    expect(t.store.has(STORAGE_KEY)).toBe(false);
    expect(await t.background.handle({ type: "state" }, popup)).toEqual({ ok: true, connected: false });
  });

  it("an expired stored token counts as not connected", async () => {
    const t = setup();
    t.store.set(STORAGE_KEY, { token: TOKEN, expires_at: new Date(Date.now() - 1000).toISOString() });
    expect(await t.background.handle({ type: "state" }, popup)).toEqual({ ok: true, connected: false });
  });

  it("requests nothing when not connected", async () => {
    const t = setup();
    for (const message of [{ type: "list" }, { type: "fill", itemId: 7, tabId: 3 }, { type: "applied", itemId: 7, confirm: true }] as const) {
      expect(await t.background.handle(message, popup)).toEqual({ ok: false, error: "not_connected" });
    }
    expect(t.fetchFake).not.toHaveBeenCalled();
    expect(t.executeScript).not.toHaveBeenCalled();
    expect(t.sendMessage).not.toHaveBeenCalled();
  });

  it("disconnect revokes the token on the server, then removes it", async () => {
    const t = setup({ token: true, respond: (url) => (url.endsWith("/extension/revoke") ? new Response(null, { status: 204 }) : json({}, 404)) });
    expect(await t.background.handle({ type: "disconnect" }, popup)).toEqual({ ok: true, connected: false, revoked: true });
    expect(t.calls).toEqual(["POST /extension/revoke"]);
    expect(new Headers(t.requests[0].init.headers).get("Authorization")).toBe(`Bearer ${TOKEN}`);
    expect(t.store.has(STORAGE_KEY)).toBe(false);
  });

  it("disconnect still clears the token when the server cannot be reached", async () => {
    const t = setup({ token: true, respond: () => json({ detail: "x" }, 500) });
    expect(await t.background.handle({ type: "disconnect" }, popup)).toEqual({ ok: true, connected: false, revoked: false });
    expect(t.store.has(STORAGE_KEY)).toBe(false);
  });

  it("disconnect without a stored token makes no request", async () => {
    const t = setup();
    expect(await t.background.handle({ type: "disconnect" }, popup)).toEqual({ ok: true, connected: false, revoked: false });
    expect(t.fetchFake).not.toHaveBeenCalled();
  });
});

describe("applied", () => {
  it("is sent only from the explicit confirm message", async () => {
    const t = setup({ token: true });
    await t.background.handle({ type: "state" }, popup);
    await t.background.handle({ type: "list" }, popup);
    await t.background.handle({ type: "fill", itemId: 7, tabId: 3 }, popup);
    await t.background.handle({ type: "disconnect" }, popup);
    expect(t.calls.some((c) => c.includes("/applied"))).toBe(false);

    const t2 = setup({ token: true });
    expect(await t2.background.handle({ type: "applied", itemId: 7 } as never, popup)).toEqual({ ok: false, error: "confirmation_required" });
    expect(await t2.background.handle({ type: "applied", itemId: 7, confirm: "yes" } as never, popup)).toEqual({ ok: false, error: "confirmation_required" });
    expect(t2.calls).toEqual([]);
    expect(await t2.background.handle({ type: "applied", itemId: 7, confirm: true }, popup)).toEqual({ ok: true, connected: true });
    expect(t2.calls).toEqual(["POST /extension/packs/7/applied"]);
  });

  it("reports a conflict when the server refuses", async () => {
    const t = setup({ token: true, respond: () => json({ detail: "x" }, 409) });
    expect(await t.background.handle({ type: "applied", itemId: 7, confirm: true }, popup)).toEqual({ ok: false, error: "conflict" });
    expect(t.store.has(STORAGE_KEY)).toBe(true);
  });
});

describe("fill", () => {
  it("injects the content script and sends the pack without the token", async () => {
    const t = setup({ token: true });
    const reply = await t.background.handle({ type: "fill", itemId: 7, tabId: 3 }, popup);
    expect(reply).toMatchObject({ ok: true, report: { filled: [{ key: "email" }] } });
    expect(t.executeScript).toHaveBeenCalledWith({ target: { tabId: 3 }, files: ["content.js"] });
    expect(t.executeScript.mock.invocationCallOrder[0]).toBeGreaterThan(t.fetchFake.mock.invocationCallOrder[1]);
    const [tabId, message] = t.sendMessage.mock.calls[0] as unknown as [number, { type: string; pack: Record<string, unknown> }];
    expect(tabId).toBe(3);
    expect(message.type).toBe("skillradar.fill");
    expect(Object.keys(message.pack).sort()).toEqual(["answers", "cover_letter", "cv", "profile"]);
    expect(JSON.stringify(message)).not.toContain(TOKEN);
    expect(JSON.stringify(message)).not.toContain("skx_");
    expect(message.pack.cv).toEqual({ filename: "skillradar-cv-7.pdf", mime: "application/pdf", base64: "JVBERg==" });
    expect(t.calls).toEqual(["GET /extension/packs/7", "GET /extension/packs/7/cv?format=pdf"]);
  });

  it("skips the CV download when the pack has none, and reports a failed injection", async () => {
    const t = setup({ token: true, respond: () => json({ ...PACK_JSON, cv: { available: false, filename: null, formats: [] } }) });
    await t.background.handle({ type: "fill", itemId: 7, tabId: 3 }, popup);
    expect(t.calls).toEqual(["GET /extension/packs/7"]);
    expect((t.sendMessage.mock.calls[0] as unknown as [number, { pack: { cv: unknown } }])[1].pack.cv).toBeNull();
    t.executeScript.mockRejectedValueOnce(new Error("no access"));
    expect(await t.background.handle({ type: "fill", itemId: 7, tabId: 3 }, popup)).toEqual({ ok: false, error: "fill_failed" });
  });

  it("validates ids", async () => {
    const t = setup({ token: true });
    expect(await t.background.handle({ type: "fill", itemId: "7", tabId: 3 } as never, popup)).toEqual({ ok: false, error: "bad_request" });
    expect(t.fetchFake).not.toHaveBeenCalled();
  });
});

describe("senders", () => {
  it("ignores content scripts and other extensions", async () => {
    const t = setup({ token: true });
    expect(await t.background.handle({ type: "applied", itemId: 7, confirm: true }, { id: "ext-id", tab: { id: 1 } })).toEqual({ ok: false, error: "forbidden" });
    expect(await t.background.handle({ type: "list" }, { id: "other-ext" })).toEqual({ ok: false, error: "forbidden" });
    expect(t.fetchFake).not.toHaveBeenCalled();
  });

  it("answers unknown message types with bad_request", async () => {
    const t = setup({ token: true });
    expect(await t.background.handle({ type: "dance" } as never, popup)).toEqual({ ok: false, error: "bad_request" });
  });
});
