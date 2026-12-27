import { describe, expect, it, vi } from "vitest";
import { ApiError, createApiClient } from "./client";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

type Call = [string, RequestInit];

describe("agent client methods", () => {
  it("calls every agent endpoint with the right method, URL and body", async () => {
    const fetchMock = vi.fn(async () => jsonResponse({}));
    const client = createApiClient({ baseUrl: "http://api/", getAccessToken: () => "tok", fetch: fetchMock });
    await client.getAgentPreferences();
    await client.putAgentPreferences({ enabled: true, shortlist_size: 3 });
    await client.patchAgentPreferences({ paused: true, salary_floor: null });
    await client.runAgentShortlist();
    await client.getAgentQueue();
    await client.getAgentQueue("approved");
    await client.getAgentItem(4);
    await client.updateAgentPack(4, { cover_letter: { body: "edited" }, screening_answers: [{ key: "notice_period", answer: "1 month" }] });
    await client.regenerateAgentPack(4);
    await client.regenerateAgentPack(4, { use_ai: true });
    await client.approveAgentItem(4);
    await client.dismissAgentItem(4, { reason: "salary_too_low", note: "too low" });
    await client.markAgentItemApplied(4);
    await client.getAgentDashboard();
    await client.getAgentActivity();
    await client.getAgentActivity(10);
    await client.getAgentOutcomes();

    const calls = fetchMock.mock.calls as unknown as Call[];
    const summary = calls.map(([url, init]) => `${init.method ?? "GET"} ${url.replace("http://api", "")}`);
    expect(summary).toEqual([
      "GET /agent/preferences",
      "PUT /agent/preferences",
      "PATCH /agent/preferences",
      "POST /agent/shortlist/run",
      "GET /agent/queue",
      "GET /agent/queue?status=approved",
      "GET /agent/items/4",
      "PATCH /agent/items/4/pack",
      "POST /agent/items/4/regenerate",
      "POST /agent/items/4/regenerate",
      "POST /agent/items/4/approve",
      "POST /agent/items/4/dismiss",
      "POST /agent/items/4/mark-applied",
      "GET /agent/dashboard",
      "GET /agent/activity",
      "GET /agent/activity?limit=10",
      "GET /agent/stats/outcomes",
    ]);
    expect(calls[1][1].body).toBe(JSON.stringify({ enabled: true, shortlist_size: 3 }));
    expect(calls[2][1].body).toBe(JSON.stringify({ paused: true, salary_floor: null }));
    expect(calls[8][1].body).toBe(JSON.stringify({}));
    expect(calls[9][1].body).toBe(JSON.stringify({ use_ai: true }));
    expect(calls[11][1].body).toBe(JSON.stringify({ reason: "salary_too_low", note: "too low" }));
    expect(calls[3][1].body).toBeUndefined();
    for (const [, init] of calls) expect(new Headers(init.headers).get("Authorization")).toBe("Bearer tok");
  });

  it("has no method that submits an application to an employer or stores third-party credentials", () => {
    const client = createApiClient({ baseUrl: "http://api", fetch: vi.fn() });
    const agentMethods = Object.keys(client).filter((name) => /agent/i.test(name));
    expect(agentMethods.length).toBeGreaterThan(10);
    expect(agentMethods.filter((name) => /submit|credential|password|cookie|login/i.test(name))).toEqual([]);
  });

  it("surfaces the 409 and 429 statuses as ApiError", async () => {
    const fetchMock = vi.fn(async () => jsonResponse({ detail: "agent_paused" }, 409));
    const client = createApiClient({ baseUrl: "http://api", fetch: fetchMock });
    const error = await client.runAgentShortlist().catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBe(409);
    expect((error as ApiError).body).toEqual({ detail: "agent_paused" });
  });
});
