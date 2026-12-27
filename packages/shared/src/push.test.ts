import { describe, expect, it, vi } from "vitest";
import { ApiError, createApiClient } from "./client";
function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}
type Call = [string, RequestInit];
describe("push and notification settings client methods", () => {
  it("calls every endpoint with the right method, URL and body", async () => {
    const fetchMock = vi.fn(async (_url: string, init?: RequestInit) => (init?.method === "DELETE" ? new Response(null, { status: 204 }) : jsonResponse({})));
    const client = createApiClient({ baseUrl: "http://api/", getAccessToken: () => "tok", fetch: fetchMock });
    await client.registerPushDevice({ expo_token: "ExponentPushToken[abcdefghijkl]", platform: "ios" });
    await client.listPushDevices();
    await expect(client.deletePushDevice(3)).resolves.toBeUndefined();
    await client.getNotificationSettings();
    await client.putNotificationSettings({ quiet_start: "22:00", quiet_end: "07:00", kinds: { near_miss: false } });
    const calls = fetchMock.mock.calls as unknown as Call[];
    expect(calls.map(([url, init]) => `${init.method ?? "GET"} ${url.replace("http://api", "")}`)).toEqual([
      "POST /push/devices",
      "GET /push/devices",
      "DELETE /push/devices/3",
      "GET /notification-settings",
      "PUT /notification-settings",
    ]);
    expect(calls[0][1].body).toBe(JSON.stringify({ expo_token: "ExponentPushToken[abcdefghijkl]", platform: "ios" }));
    expect(calls[4][1].body).toBe(JSON.stringify({ quiet_start: "22:00", quiet_end: "07:00", kinds: { near_miss: false } }));
    for (const [, init] of calls) expect(new Headers(init.headers).get("Authorization")).toBe("Bearer tok");
  });
  it("surfaces the device limit as ApiError", async () => {
    const fetchMock = vi.fn(async () => jsonResponse({ detail: "device_limit_reached" }, 409));
    const client = createApiClient({ baseUrl: "http://api", fetch: fetchMock });
    await expect(client.registerPushDevice({ expo_token: "ExponentPushToken[abcdefghijkl]", platform: "android" })).rejects.toBeInstanceOf(ApiError);
  });
});
