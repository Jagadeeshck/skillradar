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
  it("calls the job seeker endpoints with the right method, URL, body and bearer token", async () => {
    const fetchMock = vi.fn(async () => jsonResponse({}));
    const client = createApiClient({ baseUrl: "http://api", getAccessToken: () => "tok", fetch: fetchMock });
    await client.getJobMatch(3);
    await client.getJobMatch(3, 9);
    await client.createApplication({ job_id: 3 });
    await client.listApplications("applied");
    await client.getApplication(5);
    await client.updateApplication(5, { status: "applied", notes: "n" });
    await client.createAlert({ name: "a", criteria: { keyword: "python" } });
    await client.listAlerts();
    await client.updateAlert(2, { is_active: false });
    await client.runAlertsNow();
    await client.listNotifications({ unreadOnly: true, limit: 5 });
    await client.getUnreadCount();
    await client.markNotificationRead(4);
    await client.markAllNotificationsRead();
    const calls = fetchMock.mock.calls.map((call) => {
      const [url, init] = call as unknown as [string, RequestInit];
      return { url, method: init.method ?? "GET", body: init.body, auth: new Headers(init.headers).get("Authorization") };
    });
    expect(calls.map((c) => `${c.method} ${c.url}`)).toEqual([
      "GET http://api/jobs/3/match",
      "GET http://api/jobs/3/match?resume_profile_id=9",
      "POST http://api/applications",
      "GET http://api/applications?status=applied",
      "GET http://api/applications/5",
      "PATCH http://api/applications/5",
      "POST http://api/job-alerts",
      "GET http://api/job-alerts",
      "PATCH http://api/job-alerts/2",
      "POST http://api/job-alerts/run",
      "GET http://api/notifications?unread_only=true&limit=5",
      "GET http://api/notifications/unread-count",
      "POST http://api/notifications/4/read",
      "POST http://api/notifications/read-all",
    ]);
    expect(calls[2].body).toBe(JSON.stringify({ job_id: 3 }));
    expect(calls[5].body).toBe(JSON.stringify({ status: "applied", notes: "n" }));
    expect(calls[8].body).toBe(JSON.stringify({ is_active: false }));
    expect(calls.every((c) => c.auth === "Bearer tok")).toBe(true);
  });
  it("handles 204 on DELETE without parsing a body", async () => {
    const fetchMock = vi.fn(async () => new Response(null, { status: 204 }));
    const client = createApiClient({ baseUrl: "http://api", getAccessToken: () => "tok", fetch: fetchMock });
    await expect(client.deleteApplication(5)).resolves.toBeUndefined();
    await expect(client.deleteAlert(2)).resolves.toBeUndefined();
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("http://api/applications/5");
    expect(init.method).toBe("DELETE");
    expect(new Headers(init.headers).get("Authorization")).toBe("Bearer tok");
    expect((fetchMock.mock.calls[1] as unknown as [string, RequestInit])[0]).toBe("http://api/job-alerts/2");
  });
  it("throws ApiError on 404 for application lookups", async () => {
    const fetchMock = vi.fn(async () => jsonResponse({ detail: "Application not found" }, 404));
    const client = createApiClient({ baseUrl: "http://api", fetch: fetchMock });
    const error = await client.getApplication(1).catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBe(404);
  });

  it("calls the recruiter people-search endpoints", async () => {
    const fetchMock = vi.fn(async () => jsonResponse({}));
    const client = createApiClient({ baseUrl: "http://api", getAccessToken: () => "tok", fetch: fetchMock });
    await client.searchCandidates({ query: "python", page_size: 10 });
    await client.getPeopleSearchCapabilities();
    await client.listSavedSearches();
    await client.createSavedSearch({ name: "a", request: {} });
    await client.updateSavedSearch(3, { name: "b", request: { query: "x" } });
    await client.deleteSavedSearch(3).catch(() => undefined);
    const calls = (fetchMock.mock.calls as unknown as [string, RequestInit][]).map(([url, init]) => ({
      line: `${init.method ?? "GET"} ${url}`,
      body: init.body,
      auth: new Headers(init.headers).get("Authorization"),
    }));
    expect(calls.map((c) => c.line)).toEqual([
      "POST http://api/people-search/query",
      "GET http://api/people-search/capabilities",
      "GET http://api/people-search/saved",
      "POST http://api/people-search/saved",
      "PUT http://api/people-search/saved/3",
      "DELETE http://api/people-search/saved/3",
    ]);
    expect(calls[0].body).toBe(JSON.stringify({ query: "python", page_size: 10 }));
    expect(calls[4].body).toBe(JSON.stringify({ name: "b", request: { query: "x" } }));
    expect(calls.every((c) => c.auth === "Bearer tok")).toBe(true);
  });
  it("calls the public insight endpoints with filters and without a token", async () => {
    const fetchMock = vi.fn(async () => jsonResponse({}));
    const client = createApiClient({ baseUrl: "http://api", fetch: fetchMock });
    await client.getInsightsOverview({ region: "uk", limit: 5 });
    await client.getSkillTrends({ region: "eu", window_days: 60 });
    await client.getRoleTrends();
    await client.getHotJobs({ country: "DE", limit: 5 });
    await client.getSalaries({ group_by: "role", employment_type: "contract" });
    await client.getTopCompanies({ region: "all" });
    await client.getRemoteJobs();
    await client.getContractJobs({ limit: 3 });
    const calls = (fetchMock.mock.calls as unknown as [string, RequestInit][]).map(([url, init]) => ({
      url,
      auth: new Headers(init.headers).has("Authorization"),
    }));
    expect(calls.map((c) => c.url)).toEqual([
      "http://api/insights/overview?region=uk",
      "http://api/insights/trends/skills?region=eu&window_days=60",
      "http://api/insights/trends/roles",
      "http://api/insights/hot-jobs?country=DE&limit=5",
      "http://api/insights/salaries?group_by=role&employment_type=contract",
      "http://api/insights/top-companies?region=all",
      "http://api/insights/remote-jobs",
      "http://api/insights/contract-jobs?limit=3",
    ]);
    expect(calls.some((c) => c.auth)).toBe(false);
  });
  it("calls the skill demand, learning and study plan endpoints", async () => {
    const fetchMock = vi.fn(async () => jsonResponse({}));
    const client = createApiClient({ baseUrl: "http://api", getAccessToken: () => "tok", fetch: fetchMock });
    await client.getSkillDemand({ top_n: 20, region: "uk" });
    await client.listLearningResources({ skill: "Python", is_free: true });
    await client.createStudyPlan({ weeks: 4, free_only: true });
    await client.listStudyPlans();
    await client.getStudyPlan(5);
    await client.deleteStudyPlan(5).catch(() => undefined);
    const calls = (fetchMock.mock.calls as unknown as [string, RequestInit][]).map(([url, init]) => ({
      line: `${init.method ?? "GET"} ${url}`,
      body: init.body,
      auth: new Headers(init.headers).get("Authorization"),
    }));
    expect(calls.map((c) => c.line)).toEqual([
      "GET http://api/skills/demand?top_n=20&region=uk",
      "GET http://api/learning-resources?skill=Python&is_free=true",
      "POST http://api/study-plans",
      "GET http://api/study-plans",
      "GET http://api/study-plans/5",
      "DELETE http://api/study-plans/5",
    ]);
    expect(calls[2].body).toBe(JSON.stringify({ weeks: 4, free_only: true }));
    expect(calls.every((c) => c.auth === "Bearer tok")).toBe(true);
  });
  it("calls the resume tool endpoints", async () => {
    const fetchMock = vi.fn(async () => jsonResponse({}));
    const client = createApiClient({ baseUrl: "http://api", getAccessToken: () => "tok", fetch: fetchMock });
    await client.atsCheck(new Blob(["cv"], { type: "text/plain" }), { jobId: 7, variant: "en-US" });
    await client.atsCheck(null, { targetRole: "Backend Engineering" });
    await client.spellcheck();
    await client.spellcheck("en-US");
    await client.getResumeCompleteness();
    const calls = (fetchMock.mock.calls as unknown as [string, RequestInit][]).map(([url, init]) => ({ url, init }));
    expect(calls.map((c) => `${c.init.method ?? "GET"} ${c.url}`)).toEqual([
      "POST http://api/resume/ats-check",
      "POST http://api/resume/ats-check",
      "POST http://api/resume/spellcheck",
      "POST http://api/resume/spellcheck",
      "GET http://api/resume/completeness",
    ]);
    const withFile = calls[0].init.body as FormData;
    expect(withFile.has("file")).toBe(true);
    expect(withFile.get("job_id")).toBe("7");
    expect(withFile.get("variant")).toBe("en-US");
    expect(new Headers(calls[0].init.headers).has("Content-Type")).toBe(false);
    const noFile = calls[1].init.body as FormData;
    expect(noFile.has("file")).toBe(false);
    expect(noFile.get("target_role")).toBe("Backend Engineering");
    expect(calls[2].init.body).toBe(JSON.stringify({ variant: "en-GB" }));
    expect(calls[3].init.body).toBe(JSON.stringify({ variant: "en-US" }));
    expect(calls.every((c) => new Headers(c.init.headers).get("Authorization") === "Bearer tok")).toBe(true);
  });
  it("calls the resume document endpoints", async () => {
    const fetchMock = vi.fn(async () => jsonResponse({}));
    const client = createApiClient({ baseUrl: "http://api", getAccessToken: () => "tok", fetch: fetchMock });
    await client.createResumeDocument();
    await client.listResumeDocuments();
    await client.getResumeDocument(4);
    await client.updateResumeDocument(4, { title: "My CV" });
    await client.createRewriteSuggestions(4, { job_id: 9, use_ai: false });
    await client.listRewriteSuggestions(4);
    await client.acceptRewriteSuggestion(11);
    await client.rejectRewriteSuggestion(12);
    await client.tailorResumeDocument(4, 9);
    const calls = (fetchMock.mock.calls as unknown as [string, RequestInit][]).map(([url, init]) => ({ url, init }));
    expect(calls.map((c) => `${c.init.method ?? "GET"} ${c.url}`)).toEqual([
      "POST http://api/resume-documents/from-profile",
      "GET http://api/resume-documents",
      "GET http://api/resume-documents/4",
      "PATCH http://api/resume-documents/4",
      "POST http://api/resume-documents/4/suggestions",
      "GET http://api/resume-documents/4/suggestions",
      "POST http://api/resume-documents/suggestions/11/accept",
      "POST http://api/resume-documents/suggestions/12/reject",
      "POST http://api/resume-documents/4/tailor",
    ]);
    expect(calls[0].init.body).toBe("{}");
    expect(calls[3].init.body).toBe(JSON.stringify({ title: "My CV" }));
    expect(calls[4].init.body).toBe(JSON.stringify({ job_id: 9, use_ai: false }));
    expect(calls[8].init.body).toBe(JSON.stringify({ job_id: 9 }));
    expect(calls.every((c) => new Headers(c.init.headers).get("Authorization") === "Bearer tok")).toBe(true);
    expect(calls.every((c) => !c.url.includes("tok"))).toBe(true);
  });
  it("downloads a resume document as a Blob with the token in the header only", async () => {
    const fetchMock = vi.fn(async () => new Response(new Uint8Array([37, 80, 68, 70]), { status: 200, headers: { "Content-Type": "application/pdf" } }));
    const client = createApiClient({ baseUrl: "http://api", getAccessToken: () => "secret-token", fetch: fetchMock });
    const blob = await client.downloadResumeDocument(4, "pdf");
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("http://api/resume-documents/4/download?format=pdf");
    expect(url).not.toContain("secret-token");
    expect(new Headers(init.headers).get("Authorization")).toBe("Bearer secret-token");
    expect(blob).toBeInstanceOf(Blob);
    expect(blob.size).toBe(4);
  });
  it("throws ApiError when a download fails", async () => {
    const fetchMock = vi.fn(async () => jsonResponse({ detail: "Resume document not found" }, 404));
    const client = createApiClient({ baseUrl: "http://api", fetch: fetchMock });
    const error = await client.downloadResumeDocument(9, "docx").catch((e: unknown) => e);
    expect(error).toBeInstanceOf(ApiError);
    expect((error as ApiError).status).toBe(404);
  });
  it("calls the application document and interview prep routes", async () => {
    const fetchMock = vi.fn(async () => jsonResponse({}));
    const client = createApiClient({ baseUrl: "http://api", getAccessToken: () => "tok", fetch: fetchMock });
    await client.generateApplicationDocument(3, "cover_letter");
    await client.listApplicationDocuments(3);
    await client.updateApplicationDocument(5, { body: "Dear Hiring Team," });
    await client.createInterviewPrep({ job_id: 9 });
    await client.updateInterviewChecklist(2, [{ key: "logistics", done: true }]);
    await client.practiceInterviewAnswer(2, { question_key: "python-1", answer: "text" });
    await client.listInterviewAttempts(2);
    const calls = (fetchMock.mock.calls as unknown as [string, RequestInit][]).map(([url, init]) => ({ url, init }));
    expect(calls.map((c) => `${c.init.method ?? "GET"} ${c.url}`)).toEqual([
      "POST http://api/applications/3/documents/cover_letter/generate",
      "GET http://api/applications/3/documents",
      "PATCH http://api/application-documents/5",
      "POST http://api/interview-preps",
      "PATCH http://api/interview-preps/2/checklist",
      "POST http://api/interview-preps/2/practice",
      "GET http://api/interview-preps/2/attempts",
    ]);
    expect(calls[0].init.body).toBe(JSON.stringify({ use_ai: false }));
    expect(calls[4].init.body).toBe(JSON.stringify({ items: [{ key: "logistics", done: true }] }));
    expect(calls[5].init.body).toBe(JSON.stringify({ use_ai: false, question_key: "python-1", answer: "text" }));
  });
  it("downloads a cover letter with the token in the header only", async () => {
    const fetchMock = vi.fn(async () => new Response(new Uint8Array([80, 75]), { status: 200 }));
    const client = createApiClient({ baseUrl: "http://api", getAccessToken: () => "secret-token", fetch: fetchMock });
    const blob = await client.downloadApplicationDocument(7, "docx");
    const [url, init] = fetchMock.mock.calls[0] as unknown as [string, RequestInit];
    expect(url).toBe("http://api/application-documents/7/download?format=docx");
    expect(new Headers(init.headers).get("Authorization")).toBe("Bearer secret-token");
    expect(blob.size).toBe(2);
  });
  it("builds the skill network query from the filters and skips empty ones", async () => {
    const fetchMock = vi.fn(async () => jsonResponse({ nodes: [], edges: [] }));
    const client = createApiClient({ baseUrl: "http://api", fetch: fetchMock });
    await client.getSkillNetwork();
    await client.getSkillNetwork({ country: "GB", min_score: 0.5, min_salary: 0, role_family: "Data Engineering", limit: 50, work_mode: undefined });
    const urls = (fetchMock.mock.calls as unknown as [string, RequestInit][]).map(([url]) => url);
    expect(urls[0]).toBe("http://api/graph/skill-network");
    expect(urls[1]).toBe("http://api/graph/skill-network?country=GB&min_score=0.5&min_salary=0&role_family=Data+Engineering&limit=50");
  });
  it("builds the hybrid job search query and skips empty options", async () => {
    const fetchMock = vi.fn(async () => jsonResponse({ mode: "keyword", reason: null, semantic_text: "", parsed_filters: {}, items: [] }));
    const client = createApiClient({ baseUrl: "http://api", fetch: fetchMock });
    await client.searchJobs();
    await client.searchJobs({ q: "remote Kubernetes roles in Berlin", country: "DE", min_salary: 70000, limit: 10, offset: 0, work_mode: undefined });
    const urls = (fetchMock.mock.calls as unknown as [string, RequestInit][]).map(([url]) => url);
    expect(urls[0]).toBe("http://api/jobs/search");
    expect(urls[1]).toBe("http://api/jobs/search?q=remote+Kubernetes+roles+in+Berlin&country=DE&min_salary=70000&limit=10&offset=0");
  });
  it("loads job fit with the bearer token and an optional limit", async () => {
    const fetchMock = vi.fn(async () => jsonResponse({ mode: "keyword", reason: null, needs_resume: false, items: [] }));
    const client = createApiClient({ baseUrl: "http://api", getAccessToken: () => "secret-token", fetch: fetchMock });
    await client.getJobFit();
    await client.getJobFit(5);
    const calls = fetchMock.mock.calls as unknown as [string, RequestInit][];
    expect(calls[0][0]).toBe("http://api/jobs/fit");
    expect(calls[1][0]).toBe("http://api/jobs/fit?limit=5");
    expect(new Headers(calls[1][1].headers).get("Authorization")).toBe("Bearer secret-token");
  });
  it("puts, deletes and lists job fit feedback with the bearer token", async () => {
    const fetchMock = vi.fn(async (_url: string, init?: RequestInit) => (init?.method === "DELETE" ? new Response(null, { status: 204 }) : jsonResponse({ items: [] })));
    const client = createApiClient({ baseUrl: "http://api", getAccessToken: () => "tok", fetch: fetchMock });
    await client.putJobFitFeedback(7, { verdict: "bad", reason: "wrong_seniority" });
    await expect(client.deleteJobFitFeedback(7)).resolves.toBeUndefined();
    await client.getJobFitFeedback();
    const calls = (fetchMock.mock.calls as unknown as [string, RequestInit][]).map(([url, init]) => ({ line: `${init?.method ?? "GET"} ${url}`, body: init?.body, auth: new Headers(init?.headers).get("Authorization") }));
    expect(calls.map((c) => c.line)).toEqual(["PUT http://api/jobs/7/fit-feedback", "DELETE http://api/jobs/7/fit-feedback", "GET http://api/jobs/fit-feedback"]);
    expect(calls[0].body).toBe(JSON.stringify({ verdict: "bad", reason: "wrong_seniority" }));
    expect(calls.every((c) => c.auth === "Bearer tok")).toBe(true);
  });
  it("loads the profile overview with the bearer token and an optional refresh", async () => {
    const fetchMock = vi.fn(async () => jsonResponse({ onboarding: true, resume: null }));
    const client = createApiClient({ baseUrl: "http://api", getAccessToken: () => "secret-token", fetch: fetchMock });
    await client.getProfileOverview();
    await client.getProfileOverview(true);
    const calls = fetchMock.mock.calls as unknown as [string, RequestInit][];
    expect(calls[0][0]).toBe("http://api/profile/overview");
    expect(calls[1][0]).toBe("http://api/profile/overview?refresh=true");
    expect(new Headers(calls[1][1].headers).get("Authorization")).toBe("Bearer secret-token");
  });
 it("calls the career role endpoints with the bearer token", async () => {
    const fetchMock = vi.fn(async () => jsonResponse({}));
    const client = createApiClient({ baseUrl: "http://api", getAccessToken: () => "secret-token", fetch: fetchMock });
    await client.getCareerRoles();
    await client.getCareerRoles(true);
    await client.setCareerRolePreference("siem-engineer", "hidden");
    const calls = fetchMock.mock.calls as unknown as [string, RequestInit][];
    expect(calls[0][0]).toBe("http://api/career/roles");
    expect(calls[1][0]).toBe("http://api/career/roles?refresh=true");
    expect(calls[2][0]).toBe("http://api/career/roles/siem-engineer/preference");
    expect(calls[2][1].method).toBe("PUT");
    expect(JSON.parse(String(calls[2][1].body))).toEqual({ state: "hidden" });
    expect(new Headers(calls[2][1].headers).get("Authorization")).toBe("Bearer secret-token");
  });
  it("calls the career graph endpoint with only the selection that is set", async () => {
    const fetchMock = vi.fn(async () => jsonResponse({}));
    const client = createApiClient({ baseUrl: "http://api", getAccessToken: () => "secret-token", fetch: fetchMock });
    await client.getCareerGraph();
    await client.getCareerGraph({ role: "search-engineer", location: "city:london", company_id: 7 });
    const calls = fetchMock.mock.calls as unknown as [string, RequestInit][];
    expect(calls[0][0]).toBe("http://api/career/graph");
    expect(calls[1][0]).toBe("http://api/career/graph?role=search-engineer&location=city%3Alondon&company_id=7");
    expect(new Headers(calls[1][1].headers).get("Authorization")).toBe("Bearer secret-token");
  });
  it("calls the company endpoints with filters, the review body and the bearer token", async () => {
    const fetchMock = vi.fn(async () => jsonResponse([]));
    const client = createApiClient({ baseUrl: "http://api", getAccessToken: () => "tok", fetch: fetchMock });
    await client.listCompanies();
    await client.listCompanies({ country: "GB", skill: "Python", min_salary: 60000, sort: "remote_share", limit: 20, work_mode: undefined });
    await client.getCompanyGraph({ q: "ela", role_family: "Data Engineering" });
    await client.getCompanyProfile(7);
    await client.getRecommendedCompanies();
    await client.createCompanyReview(7, { relationship: "former", rating_culture: 4, rating_work_life: 3, rating_pay_benefits: 4, rating_management: 3, rating_growth: 5 });
    await client.reportCompanyReview(9, "spam");
    await client.deleteMyCompanyReviews(7);
    const calls = fetchMock.mock.calls as unknown as [string, RequestInit][];
    expect(calls.map(([url]) => url)).toEqual([
      "http://api/companies",
      "http://api/companies?country=GB&skill=Python&min_salary=60000&sort=remote_share&limit=20",
      "http://api/companies/graph?q=ela&role_family=Data+Engineering",
      "http://api/companies/7/profile",
      "http://api/companies/recommended?limit=10",
      "http://api/companies/7/reviews",
      "http://api/company-reviews/9/report",
      "http://api/companies/7/reviews/mine",
    ]);
    expect(calls[5][1].method).toBe("POST");
    expect(JSON.parse(calls[5][1].body as string).relationship).toBe("former");
    expect(JSON.parse(calls[6][1].body as string)).toEqual({ reason: "spam" });
    expect(calls[7][1].method).toBe("DELETE");
    expect(new Headers(calls[4][1].headers).get("Authorization")).toBe("Bearer tok");
  });

  it("gives up on a GET that never answers, so callers can show an error instead of a spinner", async () => {
    vi.useFakeTimers();
    try {
      const hang = vi.fn((_url: string, init?: RequestInit) => new Promise<Response>((_resolve, reject) => {
        init?.signal?.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")));
      }));
      const client = createApiClient({ baseUrl: "http://api", fetch: hang, timeoutMs: 5000 });
      const pending = client.listResumes().catch((e: unknown) => e);
      await vi.advanceTimersByTimeAsync(5001);
      const error = await pending;
      expect(error).toBeInstanceOf(ApiError);
      expect((error as ApiError).message).toBe("API request timed out");
    } finally {
      vi.useRealTimers();
    }
  });

  it("does not time out uploads or when the timeout is 0", async () => {
    const fetchMock = vi.fn(async (_url: string, _init?: RequestInit) => jsonResponse({ id: 1 }, 201));
    const client = createApiClient({ baseUrl: "http://api", fetch: fetchMock, timeoutMs: 5000 });
    await client.uploadResume(new File(["x"], "cv.txt"));
    expect(fetchMock.mock.calls[0][1]?.signal).toBeUndefined();
    const off = createApiClient({ baseUrl: "http://api", fetch: fetchMock, timeoutMs: 0 });
    await off.listResumes();
    expect(fetchMock.mock.calls[1][1]?.signal).toBeUndefined();
  });
});
