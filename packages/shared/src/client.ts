import type {
  CareerGraphQuery,
  CareerGraphResponse,
  CareerJobBrief,
  CareerPreferenceState,
  CareerRolesResponse,
  ProfileOverview,
  ResumeDetail,
  ResumeList,
  ResumePatch,
  ResumeScores,
  JobFitResponse,
  FitFeedbackItem,
  FitFeedbackList,
  FitFeedbackWrite,
  JobSearchResponse,
  AgentActivityRead,
  AgentDashboard,
  AgentDismiss,
  AgentItemRead,
  AgentItemStatus,
  AgentOutcomes,
  AgentPackPatch,
  AgentPackUpdated,
  AgentPreferencesPatch,
  AgentPreferencesRead,
  AgentPreferencesWrite,
  AgentRegenerate,
  AgentRunResponse,
  AlertRunResponse,
  ApplicationCreate,
  ApplicationDetail,
  ApplicationRead,
  ApplicationStatus,
  ApplicationUpdate,
  AtsCheckResponse,
  CandidateSearchRequest,
  CandidateSearchResponse,
  CompletenessResponse,
  DashboardStats,
  DiscoveredBoardRead,
  IngestionHealthResponse,
  IngestionRunCreate,
  JobFreshnessResponse,
  WebDiscoverySearchResponse,
  WebDiscoverySettingsRead,
  InsightJobList,
  InsightsOverview,
  IngestionRunRead,
  JobAlertCreate,
  JobAlertRead,
  JobAlertUpdate,
  JobMatchResponse,
  JobRead,
  JobRecommendationResponse,
  LearningResourceRead,
  MarkAllReadResponse,
  ExtensionApplied,
  ExtensionMe,
  ExtensionPack,
  ExtensionPackSummary,
  ExtensionPairingCode,
  ExtensionPairRequest,
  ExtensionPairResponse,
  ExtensionTokenRead,
  PushDeviceCreate,
  PushDeviceRead,
  NotificationRead,
  NotificationSettingsRead,
  NotificationSettingsWrite,
  ApplicationDocumentKind,
  ApplicationDocumentPatch,
  ApplicationDocumentRead,
  ApplicationDocumentUpdated,
  ChecklistUpdateItem,
  InterviewAttemptRead,
  SkillNetworkResponse,
  InterviewPrepCreate,
  InterviewPrepRead,
  InterviewPrepSummary,
  PracticeRequest,
  ResumeAnalyseResponse,
  ResumeDocumentFromProfile,
  ResumeDocumentPatch,
  ResumeDocumentRead,
  ResumeDocumentUpdated,
  RewriteAcceptResponse,
  RewriteSuggestionCreate,
  RewriteSuggestionRead,
  RewriteSuggestionsResponse,
  SavedSearchCreate,
  SalaryResponse,
  SavedSearchRead,
  SpellcheckResponse,
  SpellVariant,
  SkillDemandResponse,
  StudyPlanCreate,
  StudyPlanRead,
  TopCompaniesResponse,
  TrendResponse,
  UnreadCountResponse,
  UserCreate,
  UserRead,
  CompanyGraph,
  CompanyListItem,
  CompanyProfile,
  CompanyReviewCreate,
  CompanyReviews,
  MyCompanyReview,
  RecommendedCompanies,
  ReviewReportReason,
} from "./types";

export type FetchLike = (input: string, init?: RequestInit) => Promise<Response>;

/** React Native file descriptor accepted by FormData. */
export type NativeFile = { uri: string; name: string; type: string };

export type ApiClientOptions = {
  baseUrl: string;
  getAccessToken?: () => Promise<string | null | undefined> | string | null | undefined;
  fetch?: FetchLike;
  /** Give up on a GET that has not answered after this many ms, so a stuck server shows an error instead of a spinner. Default 20000; 0 turns it off. */
  timeoutMs?: number;
};
export const DEFAULT_GET_TIMEOUT_MS = 20_000;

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

/** Hybrid job search. q is natural language ("remote Kubernetes roles in Berlin paying over 70k"); explicit filters win over parsed ones. */
export type JobSearchOptions = {
  q?: string;
  country?: string;
  work_mode?: "remote" | "hybrid" | "onsite" | "unknown";
  min_salary?: number;
  limit?: number;
  offset?: number;
};
/** Company directory filters. country is an ISO-2 code; origin=all is admin only. */
export type CompanyFilters = {
  q?: string;
  country?: string;
  work_mode?: "remote" | "hybrid" | "onsite" | "unknown";
  role_family?: string;
  skill?: string;
  min_salary?: number;
  sort?: "open_jobs" | "name" | "remote_share";
  limit?: number;
  offset?: number;
};
/** Skill network filters. country is an ISO-2 code, min_salary is annual in the job currency, min_score is 0 to 1, limit is 1 to 300. */
export type SkillNetworkFilters = {
  country?: string;
  work_mode?: "remote" | "hybrid" | "onsite" | "unknown";
  employment_type?: "permanent" | "contract" | "freelance" | "part_time" | "internship" | "unknown";
  min_salary?: number;
  min_score?: number;
  role_family?: string;
  limit?: number;
};

/** Public market insight filters. Region is uk, eu or all; country is an ISO-2 code from the region registry. */
export type InsightFilters = { region?: string; country?: string; limit?: number };
export type TrendFilters = InsightFilters & { window_days?: 30 | 60 | 90 };
export type SalaryFilters = InsightFilters & {
  group_by?: "role" | "skill" | "country";
  role?: string;
  skill?: string;
  employment_type?: "permanent" | "contract" | "freelance" | "part_time" | "internship" | "any";
};
/** Options for the ATS check. A job takes precedence over a role family. */
export type AtsCheckOptions = { jobId?: number; targetRole?: string; variant?: SpellVariant };
export type ResumeDownloadFormat = "docx" | "pdf";
export type LearningResourceFilters = { skill?: string; is_free?: boolean; type?: string; level?: string; language?: string };

function queryString(values: Record<string, string | number | boolean | undefined>): string {
  const params = new URLSearchParams();
  Object.entries(values).forEach(([key, value]) => {
    if (value !== undefined && value !== "") params.set(key, String(value));
  });
  return params.toString() ? `?${params.toString()}` : "";
}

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

  const timeoutMs = options.timeoutMs ?? DEFAULT_GET_TIMEOUT_MS;
  async function fetchWithTimeout(url: string, init: RequestInit): Promise<Response> {
    const isGet = (init.method ?? "GET").toUpperCase() === "GET";
    if (!isGet || timeoutMs <= 0 || init.signal || typeof AbortController === "undefined") return doFetch(url, init);
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);
    try {
      return await doFetch(url, { ...init, signal: controller.signal });
    } catch (error) {
      if (controller.signal.aborted) throw new ApiError(0, "API request timed out", undefined);
      throw error;
    } finally {
      clearTimeout(timer);
    }
  }
  async function send(path: string, init: RequestInit = {}): Promise<Response> {
    const headers = new Headers(init.headers);
    const token = options.getAccessToken ? await options.getAccessToken() : null;
    if (token) headers.set("Authorization", `Bearer ${token}`);
    const response = await fetchWithTimeout(`${baseUrl}${path}`, { ...init, headers });
    if (!response.ok) {
      let body: unknown;
      try {
        body = await response.json();
      } catch {
        body = undefined;
      }
      throw new ApiError(response.status, `API request failed: ${response.status}`, body);
    }
    return response;
  }
  async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
    const response = await send(path, init);
    if (response.status === 204) return undefined as T;
    return (await response.json()) as T;
  }
  /** Binary download. The token goes in the Authorization header only, never in the URL. */
  async function requestBlob(path: string, init: RequestInit = {}): Promise<Blob> {
    return (await send(path, init)).blob();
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
    /** Public. mode is "hybrid" or "keyword"; when keyword, reason says why semantic search was not used. */
    searchJobs(options: JobSearchOptions = {}): Promise<JobSearchResponse> {
      return request<JobSearchResponse>(`/jobs/search${queryString({ ...options })}`);
    },
    /** Job seeker only. needs_resume is true (and items empty) until the user has analysed a resume. */
    getJobFit(limit?: number): Promise<JobFitResponse> {
      return request<JobFitResponse>(`/jobs/fit${queryString({ limit })}`);
    },
    /** Job seeker only. Good fit or not a fit (with a reason) on one job; replaces an earlier vote. 404 for an unknown job. */
    putJobFitFeedback(jobId: number, payload: FitFeedbackWrite): Promise<FitFeedbackItem> {
      return request<FitFeedbackItem>(`/jobs/${jobId}/fit-feedback`, jsonBody(payload, "PUT"));
    },
    /** Job seeker only. Undo: removes the caller's vote. 404 when there is none. */
    deleteJobFitFeedback(jobId: number): Promise<void> {
      return request<void>(`/jobs/${jobId}/fit-feedback`, { method: "DELETE" });
    },
    /** Job seeker only. The caller's own votes. */
    getJobFitFeedback(): Promise<FitFeedbackList> {
      return request<FitFeedbackList>("/jobs/fit-feedback");
    },
    /** Job seeker only. Without a resume the response has onboarding true and resume null. refresh skips the 60-second server cache. */
    getProfileOverview(refresh = false): Promise<ProfileOverview> {
      return request<ProfileOverview>(`/profile/overview${refresh ? "?refresh=true" : ""}`);
    },
    /** Job seeker only. Never 404s: without a resume needs_resume is true and explore lists the role families. refresh skips the 60-second server cache. */
    getCareerRoles(refresh = false): Promise<CareerRolesResponse> {
      return request<CareerRolesResponse>(`/career/roles${refresh ? "?refresh=true" : ""}`);
    },
    /** Job seeker only. state "none" clears a pin or hide. */
    setCareerRolePreference(roleId: string, state: CareerPreferenceState): Promise<{ role_id: string; state: CareerPreferenceState }> {
      return request<{ role_id: string; state: CareerPreferenceState }>(`/career/roles/${encodeURIComponent(roleId)}/preference`, jsonBody({ state }, "PUT"));
    },
    /** Job seeker only. Stateless: pass the selection so far. 422 for an unknown role or location, 404 for a company with no open roles in the selection. */
    getCareerGraph(selection: CareerGraphQuery = {}): Promise<CareerGraphResponse> {
      return request<CareerGraphResponse>(`/career/graph${queryString({ ...selection })}`);
    },
    /** Job seeker only. Fit, why, missing skills, company summary and the caller's own artefact ids for one job. 404 for a missing job. */
    getCareerJobBrief(jobId: number | string): Promise<CareerJobBrief> {
      return request<CareerJobBrief>(`/career/jobs/${encodeURIComponent(String(jobId))}/brief`);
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
    /** Public. */
    getJobFreshness(): Promise<JobFreshnessResponse> {
      return request<JobFreshnessResponse>("/jobs/freshness");
    },
    /** Admin only. */
    getIngestionHealth(): Promise<IngestionHealthResponse> {
      return request<IngestionHealthResponse>("/admin/ingestion/health");
    },
    /** Admin only. Boards found by web discovery that wait for review. */
    listDiscoveredBoards(): Promise<DiscoveredBoardRead[]> {
      return request<DiscoveredBoardRead[]>("/admin/discovered-boards");
    },
    /** Admin only. 409 when the board is not publicly reachable. */
    approveDiscoveredBoard(id: number): Promise<DiscoveredBoardRead> {
      return request<DiscoveredBoardRead>(`/admin/discovered-boards/${id}/approve`, { method: "POST" });
    },
    /** Admin only. */
    rejectDiscoveredBoard(id: number): Promise<DiscoveredBoardRead> {
      return request<DiscoveredBoardRead>(`/admin/discovered-boards/${id}/reject`, { method: "POST" });
    },
    /** Job seeker only. Default off. */
    getWebDiscoverySettings(): Promise<WebDiscoverySettingsRead> {
      return request<WebDiscoverySettingsRead>("/jobs/web-discovery/settings");
    },
    /** Job seeker only. */
    setWebDiscoveryEnabled(enabled: boolean): Promise<WebDiscoverySettingsRead> {
      return request<WebDiscoverySettingsRead>("/jobs/web-discovery/settings", jsonBody({ enabled }, "PUT"));
    },
    /** Job seeker only. Refused with reason "disabled" until the user opts in. */
    searchWebDiscovery(): Promise<WebDiscoverySearchResponse> {
      return request<WebDiscoverySearchResponse>("/jobs/web-discovery/search", { method: "POST" });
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
    /** Job seeker only. Resumes the user has uploaded, newest first, with max_resumes. List items never carry resume text. */
    listResumes(): Promise<ResumeList> {
      return request<ResumeList>("/resumes");
    },
    /** 409 at the resume limit. The first resume becomes primary. */
    uploadResume(file: Blob | NativeFile): Promise<ResumeDetail> {
      const formData = new FormData();
      formData.append("file", file as Blob);
      return request<ResumeDetail>("/resumes", { method: "POST", body: formData });
    },
    /** Rename with label (null clears) or make primary with is_primary true. */
    updateResume(id: number, payload: ResumePatch): Promise<ResumeDetail> {
      return request<ResumeDetail>(`/resumes/${id}`, jsonBody(payload, "PATCH"));
    },
    /** Drops the resume text, extracted skills and every version made from it. */
    deleteResume(id: number): Promise<void> {
      return request<void>(`/resumes/${id}`, { method: "DELETE" });
    },
    /** Replaces the file and drops the versions made from the old one. */
    replaceResumeFile(id: number, file: Blob | NativeFile): Promise<ResumeDetail> {
      const formData = new FormData();
      formData.append("file", file as Blob);
      return request<ResumeDetail>(`/resumes/${id}/file`, { method: "PUT", body: formData });
    },
    reparseResume(id: number): Promise<ResumeDetail> {
      return request<ResumeDetail>(`/resumes/${id}/reparse`, { method: "POST" });
    },
    /** Resume score and ATS-readiness score with their checks. Estimates, not a real applicant tracking system. */
    getResumeScores(id: number): Promise<ResumeScores> {
      return request<ResumeScores>(`/resumes/${id}/scores`);
    },
    /** Job seeker only. The file is optional and is never stored; without it file-level checks are not assessed. */
    atsCheck(file?: Blob | NativeFile | null, options: AtsCheckOptions = {}): Promise<AtsCheckResponse> {
      const formData = new FormData();
      if (file) formData.append("file", file as Blob);
      if (options.jobId !== undefined) formData.append("job_id", String(options.jobId));
      if (options.targetRole) formData.append("target_role", options.targetRole);
      if (options.variant) formData.append("variant", options.variant);
      return request<AtsCheckResponse>("/resume/ats-check", { method: "POST", body: formData });
    },
    /** Job seeker only. Checks the caller's latest resume text. */
    spellcheck(variant: SpellVariant = "en-GB"): Promise<SpellcheckResponse> {
      return request<SpellcheckResponse>("/resume/spellcheck", jsonBody({ variant }));
    },
    /** Job seeker only. */
    getResumeCompleteness(): Promise<CompletenessResponse> {
      return request<CompletenessResponse>("/resume/completeness");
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
    /** Public. Companies derived from live jobs, newest hiring first. */
    listCompanies(filters: CompanyFilters = {}): Promise<CompanyListItem[]> {
      return request<CompanyListItem[]>(`/companies${queryString({ ...filters })}`);
    },
    /** Public. Capped at 300 companies with their top skills and city coordinates. */
    getCompanyGraph(filters: Omit<CompanyFilters, "sort" | "limit" | "offset"> = {}): Promise<CompanyGraph> {
      return request<CompanyGraph>(`/companies/graph${queryString({ ...filters })}`);
    },
    /** Public. */
    getCompanyProfile(id: number): Promise<CompanyProfile> {
      return request<CompanyProfile>(`/companies/${id}/profile`);
    },
    /** Job seeker only. needs_resume is true until the user has analysed a resume. */
    getRecommendedCompanies(limit = 10): Promise<RecommendedCompanies> {
      return request<RecommendedCompanies>(`/companies/recommended${queryString({ limit })}`);
    },
    /** Public. Review text is only returned once the company reaches the review threshold. */
    getCompanyReviews(id: number): Promise<CompanyReviews> {
      return request<CompanyReviews>(`/companies/${id}/reviews`);
    },
    /** Job seeker only. */
    createCompanyReview(id: number, payload: CompanyReviewCreate): Promise<MyCompanyReview> {
      return request<MyCompanyReview>(`/companies/${id}/reviews`, jsonBody(payload));
    },
    /** Job seeker only. */
    getMyCompanyReviews(id: number): Promise<MyCompanyReview[]> {
      return request<MyCompanyReview[]>(`/companies/${id}/reviews/mine`);
    },
    /** Job seeker only. Removes all of the caller's reviews for that company. */
    deleteMyCompanyReviews(id: number): Promise<void> {
      return request<void>(`/companies/${id}/reviews/mine`, { method: "DELETE" });
    },
    /** Signed-in user. */
    reportCompanyReview(reviewId: number, reason: ReviewReportReason): Promise<{ reported: boolean }> {
      return request<{ reported: boolean }>(`/company-reviews/${reviewId}/report`, jsonBody({ reason }));
    },
    /** Public (no sign-in). */
    getInsightsOverview(filters: InsightFilters = {}): Promise<InsightsOverview> {
      return request<InsightsOverview>(`/insights/overview${queryString({ region: filters.region, country: filters.country })}`);
    },
    getSkillTrends(filters: TrendFilters = {}): Promise<TrendResponse> {
      return request<TrendResponse>(`/insights/trends/skills${queryString({ ...filters })}`);
    },
    getRoleTrends(filters: TrendFilters = {}): Promise<TrendResponse> {
      return request<TrendResponse>(`/insights/trends/roles${queryString({ ...filters })}`);
    },
    getHotJobs(filters: InsightFilters = {}): Promise<InsightJobList> {
      return request<InsightJobList>(`/insights/hot-jobs${queryString({ ...filters })}`);
    },
    getSalaries(filters: SalaryFilters = {}): Promise<SalaryResponse> {
      return request<SalaryResponse>(`/insights/salaries${queryString({ ...filters })}`);
    },
    getTopCompanies(filters: InsightFilters = {}): Promise<TopCompaniesResponse> {
      return request<TopCompaniesResponse>(`/insights/top-companies${queryString({ ...filters })}`);
    },
    getRemoteJobs(filters: InsightFilters = {}): Promise<InsightJobList> {
      return request<InsightJobList>(`/insights/remote-jobs${queryString({ ...filters })}`);
    },
    getContractJobs(filters: InsightFilters = {}): Promise<InsightJobList> {
      return request<InsightJobList>(`/insights/contract-jobs${queryString({ ...filters })}`);
    },
    /** Job seeker only. 404 when the user has no resume yet. */
    getSkillDemand(options: { top_n?: number; region?: string } = {}): Promise<SkillDemandResponse> {
      return request<SkillDemandResponse>(`/skills/demand${queryString({ ...options })}`);
    },
    /** Any signed-in user. */
    listLearningResources(filters: LearningResourceFilters = {}): Promise<LearningResourceRead[]> {
      return request<LearningResourceRead[]>(`/learning-resources${queryString({ ...filters })}`);
    },
    /** Job seeker only. */
    createStudyPlan(payload: StudyPlanCreate = {}): Promise<StudyPlanRead> {
      return request<StudyPlanRead>("/study-plans", jsonBody(payload));
    },
    listStudyPlans(): Promise<StudyPlanRead[]> {
      return request<StudyPlanRead[]>("/study-plans");
    },
    getStudyPlan(id: number): Promise<StudyPlanRead> {
      return request<StudyPlanRead>(`/study-plans/${id}`);
    },
    deleteStudyPlan(id: number): Promise<void> {
      return request<void>(`/study-plans/${id}`, { method: "DELETE" });
    },
    /** Job seeker only. Returns the existing base CV (200) when one already exists for the latest resume. */
    createResumeDocument(payload: Partial<ResumeDocumentFromProfile> = {}): Promise<ResumeDocumentRead> {
      return request<ResumeDocumentRead>("/resume-documents/from-profile", jsonBody(payload));
    },
    listResumeDocuments(): Promise<ResumeDocumentRead[]> {
      return request<ResumeDocumentRead[]>("/resume-documents");
    },
    getResumeDocument(id: number): Promise<ResumeDocumentRead> {
      return request<ResumeDocumentRead>(`/resume-documents/${id}`);
    },
    /** User edits are flagged in the response, not blocked. */
    updateResumeDocument(id: number, payload: ResumeDocumentPatch): Promise<ResumeDocumentUpdated> {
      return request<ResumeDocumentUpdated>(`/resume-documents/${id}`, jsonBody(payload, "PATCH"));
    },
    deleteResumeDocument(id: number): Promise<void> {
      return request<void>(`/resume-documents/${id}`, { method: "DELETE" });
    },
    createRewriteSuggestions(id: number, payload: Partial<RewriteSuggestionCreate> = {}): Promise<RewriteSuggestionsResponse> {
      return request<RewriteSuggestionsResponse>(`/resume-documents/${id}/suggestions`, jsonBody(payload));
    },
    listRewriteSuggestions(id: number): Promise<RewriteSuggestionRead[]> {
      return request<RewriteSuggestionRead[]>(`/resume-documents/${id}/suggestions`);
    },
    /** 409 when the suggestion is blocked, already decided, or the CV changed since it was made. */
    acceptRewriteSuggestion(suggestionId: number): Promise<RewriteAcceptResponse> {
      return request<RewriteAcceptResponse>(`/resume-documents/suggestions/${suggestionId}/accept`, { method: "POST" });
    },
    rejectRewriteSuggestion(suggestionId: number): Promise<RewriteSuggestionRead> {
      return request<RewriteSuggestionRead>(`/resume-documents/suggestions/${suggestionId}/reject`, { method: "POST" });
    },
    /** Creates, or replaces, the one tailored version for the job. */
    tailorResumeDocument(id: number, jobId: number): Promise<ResumeDocumentRead> {
      return request<ResumeDocumentRead>(`/resume-documents/${id}/tailor`, jsonBody({ job_id: jobId }));
    },
    downloadResumeDocument(id: number, format: ResumeDownloadFormat): Promise<Blob> {
      return requestBlob(`/resume-documents/${id}/download?format=${format}`);
    },
    /** Creates, or replaces, the cover letter or recruiter email stored with the application. */
    generateApplicationDocument(applicationId: number, kind: ApplicationDocumentKind, useAi = false): Promise<ApplicationDocumentRead> {
      return request<ApplicationDocumentRead>(`/applications/${applicationId}/documents/${kind}/generate`, jsonBody({ use_ai: useAi }));
    },
    listApplicationDocuments(applicationId: number): Promise<ApplicationDocumentRead[]> {
      return request<ApplicationDocumentRead[]>(`/applications/${applicationId}/documents`);
    },
    /** Edits are flagged, not blocked: the response lists facts that are not in the CV. */
    updateApplicationDocument(id: number, payload: ApplicationDocumentPatch): Promise<ApplicationDocumentUpdated> {
      return request<ApplicationDocumentUpdated>(`/application-documents/${id}`, jsonBody(payload, "PATCH"));
    },
    deleteApplicationDocument(id: number): Promise<void> {
      return request<void>(`/application-documents/${id}`, { method: "DELETE" });
    },
    /** Cover letters only. */
    downloadApplicationDocument(id: number, format: ResumeDownloadFormat): Promise<Blob> {
      return requestBlob(`/application-documents/${id}/download?format=${format}`);
    },
    /** Pass job_id or target_role. Returns the existing prep when one already exists for the same target. */
    createInterviewPrep(payload: InterviewPrepCreate): Promise<InterviewPrepRead> {
      return request<InterviewPrepRead>("/interview-preps", jsonBody(payload));
    },
    listInterviewPreps(): Promise<InterviewPrepSummary[]> {
      return request<InterviewPrepSummary[]>("/interview-preps");
    },
    getInterviewPrep(id: number): Promise<InterviewPrepRead> {
      return request<InterviewPrepRead>(`/interview-preps/${id}`);
    },
    updateInterviewChecklist(id: number, items: ChecklistUpdateItem[]): Promise<InterviewPrepRead> {
      return request<InterviewPrepRead>(`/interview-preps/${id}/checklist`, jsonBody({ items }, "PATCH"));
    },
    practiceInterviewAnswer(id: number, payload: PracticeRequest): Promise<InterviewAttemptRead> {
      return request<InterviewAttemptRead>(`/interview-preps/${id}/practice`, jsonBody({ use_ai: false, ...payload }));
    },
    listInterviewAttempts(id: number): Promise<InterviewAttemptRead[]> {
      return request<InterviewAttemptRead[]>(`/interview-preps/${id}/attempts`);
    },
    /** 404 when the user has no resume. */
    getSkillNetwork(filters: SkillNetworkFilters = {}): Promise<SkillNetworkResponse> {
      const params = new URLSearchParams();
      Object.entries(filters).forEach(([key, value]) => {
        if (value !== undefined && value !== "") params.set(key, String(value));
      });
      const suffix = params.toString() ? `?${params.toString()}` : "";
      return request<SkillNetworkResponse>(`/graph/skill-network${suffix}`);
    },
    deleteInterviewPrep(id: number): Promise<void> {
      return request<void>(`/interview-preps/${id}`, { method: "DELETE" });
    },
    /** SkillRadar Agent. There is no submit route: the user applies on the employer's page (plan D1). Creates default settings on first call. */
    getAgentPreferences(): Promise<AgentPreferencesRead> {
      return request<AgentPreferencesRead>("/agent/preferences");
    },
    /** Replaces every setting. */
    putAgentPreferences(payload: AgentPreferencesWrite): Promise<AgentPreferencesRead> {
      return request<AgentPreferencesRead>("/agent/preferences", jsonBody(payload, "PUT"));
    },
    /** Changes only the fields sent. null is allowed only for salary_floor. */
    patchAgentPreferences(payload: AgentPreferencesPatch): Promise<AgentPreferencesRead> {
      return request<AgentPreferencesRead>("/agent/preferences", jsonBody(payload, "PATCH"));
    },
    /** 409 agent_paused while paused, 429 manual_run_limit_reached after the daily limit. */
    runAgentShortlist(): Promise<AgentRunResponse> {
      return request<AgentRunResponse>("/agent/shortlist/run", { method: "POST" });
    },
    /** Without a status: pending and approved items. */
    getAgentQueue(status?: AgentItemStatus): Promise<AgentItemRead[]> {
      return request<AgentItemRead[]>(`/agent/queue${queryString({ status })}`);
    },
    getAgentItem(id: number): Promise<AgentItemRead> {
      return request<AgentItemRead>(`/agent/items/${id}`);
    },
    /** Edits are flagged by the guardrail in `flags`, never blocked. */
    updateAgentPack(id: number, payload: AgentPackPatch): Promise<AgentPackUpdated> {
      return request<AgentPackUpdated>(`/agent/items/${id}/pack`, jsonBody(payload, "PATCH"));
    },
    regenerateAgentPack(id: number, payload: AgentRegenerate = {}): Promise<AgentItemRead> {
      return request<AgentItemRead>(`/agent/items/${id}/regenerate`, jsonBody(payload));
    },
    /** Creates or reuses the tracker row with status saved. 409 when the item is dismissed, applied or expired. */
    approveAgentItem(id: number): Promise<AgentItemRead> {
      return request<AgentItemRead>(`/agent/items/${id}/approve`, { method: "POST" });
    },
    dismissAgentItem(id: number, payload: AgentDismiss): Promise<AgentItemRead> {
      return request<AgentItemRead>(`/agent/items/${id}/dismiss`, jsonBody(payload));
    },
    /** Call after the user submitted on the employer's page. 409 unless the item is approved. */
    markAgentItemApplied(id: number): Promise<AgentItemRead> {
      return request<AgentItemRead>(`/agent/items/${id}/mark-applied`, { method: "POST" });
    },
    getAgentDashboard(): Promise<AgentDashboard> {
      return request<AgentDashboard>("/agent/dashboard");
    },
    getAgentActivity(limit?: number): Promise<AgentActivityRead[]> {
      return request<AgentActivityRead[]>(`/agent/activity${queryString({ limit })}`);
    },
    getAgentOutcomes(): Promise<AgentOutcomes> {
      return request<AgentOutcomes>("/agent/stats/outcomes");
    },
    /** Registers or refreshes an Expo push token. 409 device_limit_reached after 10 active devices. */
    registerPushDevice(payload: PushDeviceCreate): Promise<PushDeviceRead> {
      return request<PushDeviceRead>("/push/devices", jsonBody(payload));
    },
    /** Devices carry a masked token suffix only, never the token. */
    listPushDevices(): Promise<PushDeviceRead[]> {
      return request<PushDeviceRead[]>("/push/devices");
    },
    deletePushDevice(id: number): Promise<void> {
      return request<void>(`/push/devices/${id}`, { method: "DELETE" });
    },
    getNotificationSettings(): Promise<NotificationSettingsRead> {
      return request<NotificationSettingsRead>("/notification-settings");
    },
    /** PUT replaces every setting; omitted fields return to their defaults. */
    putNotificationSettings(payload: NotificationSettingsWrite): Promise<NotificationSettingsRead> {
      return request<NotificationSettingsRead>("/notification-settings", jsonBody(payload, "PUT"));
    },
    /** Browser extension, signed-in web app: the code is shown once and expires after 120 seconds. 409 too_many_pairing_codes after 5 live codes. */
    createExtensionPairingCode(): Promise<ExtensionPairingCode> {
      return request<ExtensionPairingCode>("/agent/extension/pairing-codes", { method: "POST" });
    },
    /** Active extension tokens (never the secret). */
    listExtensionTokens(): Promise<ExtensionTokenRead[]> {
      return request<ExtensionTokenRead[]>("/agent/extension/tokens");
    },
    revokeExtensionToken(id: number): Promise<void> {
      return request<void>(`/agent/extension/tokens/${id}`, { method: "DELETE" });
    },
    /** Extension side, no credential: exchanges a pairing code for an extension token. 400 invalid_pairing_code, 429 after 5 failures a minute. */
    pairExtension(payload: ExtensionPairRequest): Promise<ExtensionPairResponse> {
      return request<ExtensionPairResponse>("/extension/pair", jsonBody(payload));
    },
    /** Extension side routes below need the extension token as the access token. */
    getExtensionMe(): Promise<ExtensionMe> {
      return request<ExtensionMe>("/extension/me");
    },
    listExtensionPacks(): Promise<ExtensionPackSummary[]> {
      return request<ExtensionPackSummary[]>("/extension/packs");
    },
    getExtensionPack(id: number): Promise<ExtensionPack> {
      return request<ExtensionPack>(`/extension/packs/${id}`);
    },
    downloadExtensionCv(id: number, format: ResumeDownloadFormat): Promise<Blob> {
      return requestBlob(`/extension/packs/${id}/cv${queryString({ format })}`);
    },
    /** Extension side: revokes the presented token only (204). A revoked token gets 401 here and on every extension route. */
    revokeOwnExtensionToken(): Promise<void> {
      return request<void>("/extension/revoke", { method: "POST" });
    },
    /** 409 unless the item is approved. */
    markExtensionPackApplied(id: number): Promise<ExtensionApplied> {
      return request<ExtensionApplied>(`/extension/packs/${id}/applied`, { method: "POST" });
    },
  };
}

export type ApiClient = ReturnType<typeof createApiClient>;
