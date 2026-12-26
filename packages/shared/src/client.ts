import type {
  AlertRunResponse,
  ApplicationCreate,
  ApplicationDetail,
  ApplicationRead,
  ApplicationStatus,
  ApplicationUpdate,
  CandidateSearchRequest,
  CandidateSearchResponse,
  DashboardStats,
  IngestionRunCreate,
  IngestionRunRead,
  JobAlertCreate,
  JobAlertRead,
  JobAlertUpdate,
  JobMatchResponse,
  JobRead,
  JobRecommendationResponse,
  MarkAllReadResponse,
  NotificationRead,
  ResumeAnalyseResponse,
  SavedSearchCreate,
  SavedSearchRead,
  UnreadCountResponse,
  UserCreate,
  UserRead,
} from "./types";

export type FetchLike = (input: string, init?: RequestInit) => Promise<Response>;

/** React Native file descriptor accepted by FormData. */
export type NativeFile = { uri: string; name: string; type: string };

export type ApiClientOptions = {
  baseUrl: string;
  getAccessToken?: () => Promise<string | null | undefined> | string | null | undefined;
  fetch?: FetchLike;
};

export type JobFilters = {
  keyword?: string;
  company?: string;
  city?: string;
  country?: string;
  remote_policy?: string;
  role_family?: string;
  skill?: string;
  min_skillradar_score?: number | string;
};

export class ApiError extends Error {
  readonly status: number;
  readonly body: unknown;

  constructor(status: number, message: string, body?: unknown) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.body = body;
  }
}

export function createApiClient(options: ApiClientOptions) {
  const baseUrl = options.baseUrl.replace(/\/+$/, "");
  const doFetch: FetchLike = options.fetch ?? ((input, init) => fetch(input, init));

  async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const headers = new Headers(init.headers);
    const token = options.getAccessToken ? await options.getAccessToken() : null;
    if (token) headers.set("Authorization", `Bearer ${token}`);
    const response = await doFetch(`${baseUrl}${path}`, { ...init, headers });
    if (!response.ok) {
      let body: unknown;
      try {
        body = await response.json();
      } catch {
        body = undefined;
      }
      throw new ApiError(response.status, `API request failed: ${response.status}`, body);
    }
    if (response.status === 204) return undefined as T;
    return (await response.json()) as T;
  }

  function jsonBody(payload: unknown, method = "POST"): RequestInit {
    return {
      method,
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    };
  }

  return {
    listJobs(filters: JobFilters = {}): Promise<JobRead[]> {
      const params = new URLSearchParams();
      Object.entries(filters).forEach(([key, value]) => {
        if (value !== undefined && value !== "") params.set(key, String(value));
      });
      const suffix = params.toString() ? `?${params.toString()}` : "";
      return request<JobRead[]>(`/jobs${suffix}`);
    },
    getJob(id: number | string): Promise<JobRead> {
      return request<JobRead>(`/jobs/${encodeURIComponent(String(id))}`);
    },
    getDashboardStats(): Promise<DashboardStats> {
      return request<DashboardStats>("/dashboard/stats");
    },
    getMe(): Promise<UserRead> {
      return request<UserRead>("/me");
    },
    registerMe(payload: UserCreate): Promise<UserRead> {
      return request<UserRead>("/me", jsonBody(payload));
    },
    /** Admin only. */
    listIngestionRuns(): Promise<IngestionRunRead[]> {
      return request<IngestionRunRead[]>("/ingestion/runs");
    },
    /** Admin only. */
    createIngestionRun(payload: IngestionRunCreate): Promise<IngestionRunRead> {
      return request<IngestionRunRead>("/ingestion/runs", jsonBody(payload));
    },
    /** Admin only. */
    seedJobs(): Promise<JobRead[]> {
      return request<JobRead[]>("/seed", { method: "POST" });
    },
    analyseResume(file: Blob | NativeFile): Promise<ResumeAnalyseResponse> {
      const formData = new FormData();
      // React Native accepts {uri,name,type} objects in place of a Blob.
      formData.append("file", file as Blob);
      return request<ResumeAnalyseResponse>("/resume/analyse", { method: "POST", body: formData });
    },
    getJobRecommendations(resumeProfileId: number, limit?: number): Promise<JobRecommendationResponse> {
      return request<JobRecommendationResponse>(
        "/recommendations/jobs",
        jsonBody({ resume_profile_id: resumeProfileId, ...(limit ? { limit } : {}) }),
      );
    },
    /** Job seeker only. Defaults to the caller's newest resume. */
    getJobMatch(jobId: number | string, resumeProfileId?: number): Promise<JobMatchResponse> {
      const suffix = resumeProfileId !== undefined ? `?resume_profile_id=${resumeProfileId}` : "";
      return request<JobMatchResponse>(`/jobs/${encodeURIComponent(String(jobId))}/match${suffix}`);
    },
    /** Job seeker only. Returns the existing row (200) when the job is already tracked. */
    createApplication(payload: ApplicationCreate): Promise<ApplicationRead> {
      return request<ApplicationRead>("/applications", jsonBody(payload));
    },
    listApplications(status?: ApplicationStatus): Promise<ApplicationRead[]> {
      return request<ApplicationRead[]>(`/applications${status ? `?status=${status}` : ""}`);
    },
    getApplication(id: number): Promise<ApplicationDetail> {
      return request<ApplicationDetail>(`/applications/${id}`);
    },
    updateApplication(id: number, payload: ApplicationUpdate): Promise<ApplicationDetail> {
      return request<ApplicationDetail>(`/applications/${id}`, jsonBody(payload, "PATCH"));
    },
    deleteApplication(id: number): Promise<void> {
      return request<void>(`/applications/${id}`, { method: "DELETE" });
    },
    createAlert(payload: JobAlertCreate): Promise<JobAlertRead> {
      return request<JobAlertRead>("/job-alerts", jsonBody(payload));
    },
    listAlerts(): Promise<JobAlertRead[]> {
      return request<JobAlertRead[]>("/job-alerts");
    },
    updateAlert(id: number, payload: JobAlertUpdate): Promise<JobAlertRead> {
      return request<JobAlertRead>(`/job-alerts/${id}`, jsonBody(payload, "PATCH"));
    },
    deleteAlert(id: number): Promise<void> {
      return request<void>(`/job-alerts/${id}`, { method: "DELETE" });
    },
    runAlertsNow(): Promise<AlertRunResponse> {
      return request<AlertRunResponse>("/job-alerts/run", { method: "POST" });
    },
    listNotifications(options: { unreadOnly?: boolean; limit?: number } = {}): Promise<NotificationRead[]> {
      const params = new URLSearchParams();
      if (options.unreadOnly) params.set("unread_only", "true");
      if (options.limit) params.set("limit", String(options.limit));
      const suffix = params.toString() ? `?${params.toString()}` : "";
      return request<NotificationRead[]>(`/notifications${suffix}`);
    },
    getUnreadCount(): Promise<UnreadCountResponse> {
      return request<UnreadCountResponse>("/notifications/unread-count");
    },
    markNotificationRead(id: number): Promise<NotificationRead> {
      return request<NotificationRead>(`/notifications/${id}/read`, { method: "POST" });
    },
    markAllNotificationsRead(): Promise<MarkAllReadResponse> {
      return request<MarkAllReadResponse>("/notifications/read-all", { method: "POST" });
    },
    /** Recruiter only. */
    searchCandidates(payload: CandidateSearchRequest): Promise<CandidateSearchResponse> {
      return request<CandidateSearchResponse>("/people-search/query", jsonBody(payload));
    },
    /** Recruiter only. */
    getPeopleSearchCapabilities(): Promise<Record<string, unknown>> {
      return request<Record<string, unknown>>("/people-search/capabilities");
    },
    /** Recruiter only. */
    listSavedSearches(): Promise<SavedSearchRead[]> {
      return request<SavedSearchRead[]>("/people-search/saved");
    },
    createSavedSearch(payload: SavedSearchCreate): Promise<SavedSearchRead> {
      return request<SavedSearchRead>("/people-search/saved", jsonBody(payload));
    },
    updateSavedSearch(id: number, payload: SavedSearchCreate): Promise<SavedSearchRead> {
      return request<SavedSearchRead>(`/people-search/saved/${id}`, jsonBody(payload, "PUT"));
    },
    deleteSavedSearch(id: number): Promise<void> {
      return request<void>(`/people-search/saved/${id}`, { method: "DELETE" });
    },
  };
}

export type ApiClient = ReturnType<typeof createApiClient>;
