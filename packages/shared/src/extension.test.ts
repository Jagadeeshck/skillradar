import { describe, expect, it, vi } from "vitest";
import { ApiError, createApiClient } from "./client";
function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}
type Call = [string, RequestInit];
describe("browser extension client methods", () => {
  it("calls every endpoint with the right method and URL", async () => {
    const fetchMock = vi.fn(async (url: string, init?: RequestInit) => {
      if (init?.method === "DELETE" || url.endsWith("/extension/revoke")) return new Response(null, { status: 204 });
      if (url.includes("/cv")) return new Response(new Uint8Array([37, 80, 68, 70]), { status: 200 });
      return jsonResponse({});
    });
    const client = createApiClient({ baseUrl: "http://api/", getAccessToken: () => "skx_secret", fetch: fetchMock });
    await client.createExtensionPairingCode();
    await client.listExtensionTokens();
    await expect(client.revokeExtensionToken(4)).resolves.toBeUndefined();
    await client.pairExtension({ code: "ABCDEFGHJK", name: "Laptop" });
    await client.getExtensionMe();
    await client.listExtensionPacks();
    await client.getExtensionPack(7);
    const blob = await client.downloadExtensionCv(7, "pdf");
    await client.markExtensionPackApplied(7);
    await expect(client.revokeOwnExtensionToken()).resolves.toBeUndefined();
    expect(blob.size).toBe(4);
    const calls = fetchMock.mock.calls as unknown as Call[];
    expect(calls.map(([url, init]) => `${init.method ?? "GET"} ${url.replace("http://api", "")}`)).toEqual([
      "POST /agent/extension/pairing-codes",
      "GET /agent/extension/tokens",
      "DELETE /agent/extension/tokens/4",
      "POST /extension/pair",
      "GET /extension/me",
      "GET /extension/packs",
      "GET /extension/packs/7",
      "GET /extension/packs/7/cv?format=pdf",
      "POST /extension/packs/7/applied",
      "POST /extension/revoke",
    ]);
    expect(calls[3][1].body).toBe(JSON.stringify({ code: "ABCDEFGHJK", name: "Laptop" }));
    for (const [url, init] of calls) {
      expect(new Headers(init.headers).get("Authorization")).toBe("Bearer skx_secret");
      expect(url).not.toContain("skx_secret");
    }
  });
  it("sends no Authorization header when no token is available (pairing)", async () => {
    const fetchMock = vi.fn(async () => jsonResponse({ token: "skx_x", expires_at: "2026-01-01T00:00:00Z" }));
    const client = createApiClient({ baseUrl: "http://api", getAccessToken: () => null, fetch: fetchMock });
    await client.pairExtension({ code: "ABCDEFGHJK" });
    const [, init] = (fetchMock.mock.calls as unknown as Call[])[0];
    expect(new Headers(init.headers).has("Authorization")).toBe(false);
  });
  it("surfaces 400, 401, 409 and 429 as ApiError", async () => {
    for (const status of [400, 401, 409, 429]) {
      const client = createApiClient({ baseUrl: "http://api", fetch: vi.fn(async () => jsonResponse({ detail: "nope" }, status)) });
      await expect(client.markExtensionPackApplied(1)).rejects.toMatchObject({ status });
      await expect(client.pairExtension({ code: "x" })).rejects.toBeInstanceOf(ApiError);
    }
  });
});
