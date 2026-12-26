import { describe, expect, it, vi } from "vitest";
import { ApiError, createApiClient } from "./client";

function jsonResponse(body: unknown, status = 200) {
  return new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } });
}

describe("createApiClient", () => {
  it("adds the Authorization header only when a token exists", async () => {
    const fetchMock = vi.fn(async () => jsonResponse([]));
    const withToken = createApiClient({ baseUrl: "http://api/", getAccessToken: () => "tok", fetch: fetchMock });
    await withToken.listJobs({ keyword: "python" });
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("http://api/jobs?keyword=python");
    expect(new Headers(init.headers).get("Authorization")).toBe("Bearer tok");

    const anon = createApiClient({ baseUrl: "http://api", getAccessToken: async () => null, fetch: fetchMock });
    await anon.listJobs();
    const [, anonInit] = fetchMock.mock.calls[1] as unknown as [string, RequestInit];
    expect(new Headers(anonInit.headers).has("Authorization")).toBe(false);
  });

  it("throws ApiError with the status on failures", async () => {
    const fetchMock = vi.fn(async () => jsonResponse({ detail: "not_registered" }, 404));
    const client = createApiClient({ baseUrl: "http://api", fetch: fetchMock });
    const error = await client.getMe().catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBe(404);
    expect((error as ApiError).body).toEqual({ detail: "not_registered" });
  });

  it("sends resume uploads as multipart without a JSON content type", async () => {
    const fetchMock = vi.fn(async () => jsonResponse({ summary: "ok" }));
    const client = createApiClient({ baseUrl: "http://api", fetch: fetchMock });
    await client.analyseResume(new Blob(["synthetic resume"], { type: "text/plain" }));
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("http://api/resume/analyse");
    expect(init.method).toBe("POST");
    expect(init.body).toBeInstanceOf(FormData);
    expect((init.body as FormData).has("file")).toBe(true);
    expect(new Headers(init.headers).has("Content-Type")).toBe(false);
  });

  it("posts recommendation requests as JSON", async () => {
    const fetchMock = vi.fn(async () => jsonResponse({ recommendations: [], message: "" }));
    const client = createApiClient({ baseUrl: "http://api", fetch: fetchMock });
    await client.getJobRecommendations(7);
    const [, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(init.body).toBe(JSON.stringify({ resume_profile_id: 7 }));
    expect(new Headers(init.headers).get("Content-Type")).toBe("application/json");
  });
});
