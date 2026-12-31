import {
  createApiClient,
  type JobSearchResponse,
  type JobFitResponse,
  type JobFitItem,
  type FitFeedbackItem,
  type FitFeedbackList,
  type FitFeedbackWrite,
  type AgentActivityRead,
  type AgentDashboard,
  type AgentDismiss,
  type AgentItemRead,
  type AgentItemStatus,
  type AgentOutcomes,
  type AgentPackPatch,
  type AgentPackUpdated,
  type AgentPreferencesPatch,
  type AgentPreferencesRead,
  type AgentRunResponse,
  type ExtensionPairingCode,
  type ExtensionTokenRead,
  type NotificationSettingsRead,
  type NotificationSettingsWrite,
  type PushDeviceRead,
  type AlertCriteria,
  type AlertRunResponse,
  type ApplicationDocumentKind,
  type ApplicationDocumentPatch,
  type ApplicationDocumentRead,
  type ApplicationDocumentUpdated,
  type AtsCheckResponse,
  type CompletenessResponse,
  type CareerGraphNode,
  type CareerGraphQuery,
  type CareerGraphResponse,
  type CareerJobBrief,
  type CareerPreferenceState,
  type CareerRoleItem,
  type CareerRolesResponse,
  type ProfileOverview,
  type CompanyGraph,
  type CompanyListItem,
  type CompanyProfile,
  type CompanyReviewCreate,
  type CompanyReviews,
  type MyCompanyReview,
  type RecommendedCompanies,
  type ReviewReportReason,
  type ResumeDocumentPatch,
  type ResumeDocumentRead,
  type ResumeDocumentUpdated,
  type ResumeDownloadFormat,
  type RewriteAcceptResponse,
  type RewriteSuggestionRead,
  type RewriteSuggestionsResponse,
  type SpellVariant,
  type SpellcheckResponse,
  type ApplicationDetail,
  type ChecklistUpdateItem,
  type InterviewAttemptRead,
  type InterviewPrepCreate,
  type InterviewPrepRead,
  type InterviewPrepSummary,
  type PracticeRequest,
  type SkillNetworkFilters,
  type SkillNetworkResponse,
  type ApplicationRead,
  type ApplicationStatus,
  type ApplicationUpdate,
  type CandidateSearchRequest,
  type CandidateSearchResponse,
  type JobAlertCreate,
  type JobAlertRead,
  type JobAlertUpdate,
  type JobMatchResponse,
  type NotificationRead,
  type IngestionRunRead,
  type IngestionHealthResponse,
  type JobFreshnessResponse,
  type DiscoveredBoardRead,
  type WebDiscoverySearchResponse,
  type WebDiscoverySettingsRead,
  type JobRead,
  type JobRecommendationRead,
  type JobRecommendationResponse as SharedJobRecommendationResponse,
  type InsightFilters,
  type InsightJobList,
  type InsightsOverview,
  type JobSkillRead,
  type LearningResourceRead,
  type SalaryResponse,
  type SkillDemandResponse,
  type StudyPlanCreate,
  type StudyPlanRead,
  type TopCompaniesResponse,
  type TrendResponse,
  type ResumeAnalyseResponse as SharedResumeAnalyseResponse,
  type ResumeProfileRead,
  type ResumePatch,
  type SavedSearchRead,
  type UserRead,
} from "@skillradar/shared";
import { getBrowserAccessToken } from "@/lib/supabase/client";

export type JobSkill = JobSkillRead;
export type Job = JobRead;
// The API schema types these dict entries loosely (dict[str, int | str]); keep the precise web shape.
export type DashboardStats = {
  total_jobs: number;
  open_jobs: number;
  core_tech_roles: number;
  remote_jobs: number;
  top_hiring_companies: { company: string; job_count: number }[];
  jobs_by_role_family: { role_family: string; job_count: number }[];
};
export type ResumeProfile = ResumeProfileRead;
export type ResumeAnalyseResponse = SharedResumeAnalyseResponse;
export type JobRecommendation = JobRecommendationRead;
export type JobRecommendationResponse = SharedJobRecommendationResponse;


export type IngestionRun = IngestionRunRead;

export type IngestionRunCreatePayload = {
  source: "greenhouse" | "lever" | "ashby" | "workable" | "smartrecruiters" | "adzuna" | "remoteok" | "global_banks_watchlist" | "mock_linkedin" | "mock_indeed";
  config: Record<string, string | number | boolean>;
};


const SERVER_API_URL =
  process.env.API_INTERNAL_URL ??
  process.env.NEXT_PUBLIC_API_URL ??
  "http://localhost:8000";

export const BROWSER_API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export async function getJobs(filters?: Record<string, string | string[] | undefined>): Promise<Job[]> {
  const params = new URLSearchParams();
  Object.entries(filters ?? {}).forEach(([key, value]) => {
    const actualValue = Array.isArray(value) ? value[0] : value;
    if (actualValue) params.set(key, actualValue);
  });
  const suffix = params.toString() ? `?${params.toString()}` : "";
  return fetchJson<Job[]>(`/jobs${suffix}`);
}

// Hybrid natural-language search (public). An unreachable API returns null so the page can fall back to the filter form.
export async function getJobSearch(q: string, limit = 50, includeDemo = false): Promise<JobSearchResponse | null> {
  const params = new URLSearchParams({ q, limit: String(limit) });
  if (includeDemo) params.set("include_demo", "true");
  try {
    return await fetchJson<JobSearchResponse>(`/jobs/search?${params.toString()}`);
  } catch {
    return null;
  }
}

// Companies (public). The directory and graph are derived from live jobs; an unreachable API returns null so the page shows an unavailable state.
export type CompanyQuery = Record<string, string | undefined>;
function companyQueryString(query: CompanyQuery): string {
  const params = new URLSearchParams();
  Object.entries(query).forEach(([key, value]) => {
    if (value) params.set(key, value);
  });
  return params.toString() ? `?${params.toString()}` : "";
}
export async function getCompanies(query: CompanyQuery): Promise<{ items: CompanyListItem[]; total: number } | null> {
  try {
    const response = await fetch(`${SERVER_API_URL}/companies${companyQueryString(query)}`, { next: { revalidate: 0 } });
    if (!response.ok) return null;
    const items = (await response.json()) as CompanyListItem[];
    return { items, total: Number(response.headers.get("X-Total-Count") ?? items.length) };
  } catch {
    return null;
  }
}
export async function getCompanyGraph(query: CompanyQuery): Promise<CompanyGraph | null> {
  try {
    return await fetchJson<CompanyGraph>(`/companies/graph${companyQueryString(query)}`);
  } catch {
    return null;
  }
}
export async function getCompanyProfile(id: string): Promise<CompanyProfile | null> {
  const response = await fetch(`${SERVER_API_URL}/companies/${encodeURIComponent(id)}/profile`, { next: { revalidate: 0 } });
  if (response.status === 404 || response.status === 422) return null;
  if (!response.ok) throw new Error(`API request failed: ${response.status}`);
  return response.json();
}
export async function getCompanyReviews(id: string): Promise<CompanyReviews | null> {
  try {
    return await fetchJson<CompanyReviews>(`/companies/${encodeURIComponent(id)}/reviews`);
  } catch {
    return null;
  }
}
export async function getRecommendedCompanies(): Promise<RecommendedCompanies> {
  return browserClient.getRecommendedCompanies(6);
}
export function getProfileOverview(refresh = false): Promise<ProfileOverview> {
  return browserClient.getProfileOverview(refresh);
}
export type { ProfileOverview };
export function getJobFit(limit = 20): Promise<JobFitResponse> {
  return browserClient.getJobFit(limit);
}
export function putJobFitFeedback(jobId: number, payload: FitFeedbackWrite): Promise<FitFeedbackItem> {
  return browserClient.putJobFitFeedback(jobId, payload);
}
export function deleteJobFitFeedback(jobId: number): Promise<void> {
  return browserClient.deleteJobFitFeedback(jobId);
}
export function getJobFitFeedback(): Promise<FitFeedbackList> {
  return browserClient.getJobFitFeedback();
}
export type { JobFitResponse, JobFitItem, FitFeedbackItem };
export function getCareerRoles(refresh = false): Promise<CareerRolesResponse> {
  return browserClient.getCareerRoles(refresh);
}
export function setCareerRolePreference(roleId: string, state: CareerPreferenceState): Promise<{ role_id: string; state: CareerPreferenceState }> {
  return browserClient.setCareerRolePreference(roleId, state);
}
export function getCareerJobBrief(jobId: number | string): Promise<CareerJobBrief> {
  return browserClient.getCareerJobBrief(jobId);
}
export function getCareerGraph(selection: CareerGraphQuery = {}): Promise<CareerGraphResponse> {
  return browserClient.getCareerGraph(selection);
}
export type { CareerRoleItem, CareerRolesResponse, CareerPreferenceState, CareerGraphNode, CareerGraphResponse, CareerJobBrief };
export function createCompanyReview(companyId: number, payload: CompanyReviewCreate): Promise<MyCompanyReview> {
  return browserClient.createCompanyReview(companyId, payload);
}
export function getMyCompanyReviews(companyId: number): Promise<MyCompanyReview[]> {
  return browserClient.getMyCompanyReviews(companyId);
}
export function deleteMyCompanyReviews(companyId: number): Promise<void> {
  return browserClient.deleteMyCompanyReviews(companyId);
}
export function reportCompanyReview(reviewId: number, reason: ReviewReportReason): Promise<{ reported: boolean }> {
  return browserClient.reportCompanyReview(reviewId, reason);
}
export type { CompanyGraph, CompanyListItem, CompanyProfile, CompanyReviewCreate, CompanyReviews, MyCompanyReview, RecommendedCompanies, ReviewReportReason };
export async function getJob(id: string): Promise<Job | null> {
  const response = await fetch(`${SERVER_API_URL}/jobs/${id}`, { next: { revalidate: 0 } });
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`API request failed: ${response.status}`);
  return response.json();
}

// Public market insights. Server components cache these for five minutes so the Next server, not each visitor,
// spends the API's per-IP rate limit. A failed call returns null and the page shows an unavailable state.
async function fetchInsight<T>(path: string, params: Record<string, string | number | undefined>): Promise<T | null> {
  const query = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== "") query.set(key, String(value));
  });
  const suffix = query.toString() ? `?${query.toString()}` : "";
  try {
    const response = await fetch(`${SERVER_API_URL}${path}${suffix}`, { next: { revalidate: 300 } });
    return response.ok ? ((await response.json()) as T) : null;
  } catch {
    return null;
  }
}
export type MarketFilters = { region: string; country: string };
export type MarketInsights = {
  overview: InsightsOverview | null;
  skillTrends: TrendResponse | null;
  roleTrends: TrendResponse | null;
  hotJobs: InsightJobList | null;
  salaries: SalaryResponse | null;
  topCompanies: TopCompaniesResponse | null;
  remoteJobs: InsightJobList | null;
  contractJobs: InsightJobList | null;
};
export async function getMarketInsights(filters: MarketFilters): Promise<MarketInsights> {
  const base = { region: filters.region, country: filters.country };
  const [overview, skillTrends, roleTrends, hotJobs, salaries, topCompanies, remoteJobs, contractJobs] = await Promise.all([
    fetchInsight<InsightsOverview>("/insights/overview", base),
    fetchInsight<TrendResponse>("/insights/trends/skills", { ...base, limit: 8 }),
    fetchInsight<TrendResponse>("/insights/trends/roles", { ...base, limit: 6 }),
    fetchInsight<InsightJobList>("/insights/hot-jobs", { ...base, limit: 8 }),
    fetchInsight<SalaryResponse>("/insights/salaries", { ...base, group_by: "role", limit: 8 }),
    fetchInsight<TopCompaniesResponse>("/insights/top-companies", { ...base, limit: 10 }),
    fetchInsight<InsightJobList>("/insights/remote-jobs", { ...base, limit: 6 }),
    fetchInsight<InsightJobList>("/insights/contract-jobs", { ...base, limit: 6 }),
  ]);
  return { overview, skillTrends, roleTrends, hotJobs, salaries, topCompanies, remoteJobs, contractJobs };
}
export async function getDashboardStats(): Promise<DashboardStats> {
  return fetchJson<DashboardStats>("/dashboard/stats");
}

async function fetchJson<T>(path: string): Promise<T> {
  const response = await fetch(`${SERVER_API_URL}${path}`, { next: { revalidate: 0 } });
  if (!response.ok) throw new Error(`API request failed: ${response.status}`);
  return response.json();
}





export type SeedJobsResponse = Job[];

// Resume endpoints need the signed-in user's Supabase access token as a bearer token.
const browserClient = createApiClient({ baseUrl: BROWSER_API_URL, getAccessToken: getBrowserAccessToken });

export function getMyProfile(): Promise<UserRead> {
  return browserClient.getMe();
}

export function analyseResume(file: File): Promise<ResumeAnalyseResponse> {
  return browserClient.analyseResume(file);
}

export type { ResumeDetail, ResumeList, ResumePatch, ResumeScores, ResumeSummary, ScoreCheck, ScoreReport } from "@skillradar/shared";
export function listResumes() {
  return browserClient.listResumes();
}
export function uploadResume(file: File) {
  return browserClient.uploadResume(file);
}
export function updateResume(id: number, payload: ResumePatch) {
  return browserClient.updateResume(id, payload);
}
export function deleteResume(id: number) {
  return browserClient.deleteResume(id);
}
export function replaceResumeFile(id: number, file: File) {
  return browserClient.replaceResumeFile(id, file);
}
export function reparseResume(id: number) {
  return browserClient.reparseResume(id);
}
export function getResumeScores(id: number) {
  return browserClient.getResumeScores(id);
}
export function getJobRecommendations(resumeProfileId: number): Promise<JobRecommendationResponse> {
  return browserClient.getJobRecommendations(resumeProfileId);
}

export function seedSampleJobs(): Promise<SeedJobsResponse> {
  return browserClient.seedJobs();
}

export function getIngestionRuns(): Promise<IngestionRun[]> {
  return browserClient.listIngestionRuns();
}

export function createIngestionRun(payload: IngestionRunCreatePayload): Promise<IngestionRun> {
  return browserClient.createIngestionRun(payload);
}

// Freshness (public). An unreachable API returns null so pages simply omit the badge.
export async function getJobFreshness(): Promise<JobFreshnessResponse | null> {
  try {
    const response = await fetch(`${SERVER_API_URL}/jobs/freshness`, { next: { revalidate: 60 } });
    return response.ok ? ((await response.json()) as JobFreshnessResponse) : null;
  } catch {
    return null;
  }
}
export function getIngestionHealth(): Promise<IngestionHealthResponse> {
  return browserClient.getIngestionHealth();
}
export function listDiscoveredBoards(): Promise<DiscoveredBoardRead[]> {
  return browserClient.listDiscoveredBoards();
}
export function approveDiscoveredBoard(id: number): Promise<DiscoveredBoardRead> {
  return browserClient.approveDiscoveredBoard(id);
}
export function rejectDiscoveredBoard(id: number): Promise<DiscoveredBoardRead> {
  return browserClient.rejectDiscoveredBoard(id);
}
export function getWebDiscoverySettings(): Promise<WebDiscoverySettingsRead> {
  return browserClient.getWebDiscoverySettings();
}
export function setWebDiscoveryEnabled(enabled: boolean): Promise<WebDiscoverySettingsRead> {
  return browserClient.setWebDiscoveryEnabled(enabled);
}
export function searchWebDiscovery(): Promise<WebDiscoverySearchResponse> {
  return browserClient.searchWebDiscovery();
}
export type { DiscoveredBoardRead, IngestionHealthResponse, JobFreshnessResponse, WebDiscoverySearchResponse, WebDiscoverySettingsRead };
export type { AlertCriteria, ApplicationDetail, ApplicationRead, ApplicationStatus, JobAlertRead, JobMatchResponse, NotificationRead };
export function getJobMatch(jobId: number | string): Promise<JobMatchResponse> {
  return browserClient.getJobMatch(jobId);
}
export function createApplication(jobId: number, status: ApplicationStatus = "saved"): Promise<ApplicationRead> {
  return browserClient.createApplication({ job_id: jobId, status });
}
export function listApplications(status?: ApplicationStatus): Promise<ApplicationRead[]> {
  return browserClient.listApplications(status);
}
export function updateApplication(id: number, payload: ApplicationUpdate): Promise<ApplicationDetail> {
  return browserClient.updateApplication(id, payload);
}
export function deleteApplication(id: number): Promise<void> {
  return browserClient.deleteApplication(id);
}
export function listAlerts(): Promise<JobAlertRead[]> {
  return browserClient.listAlerts();
}
export function createAlert(payload: JobAlertCreate): Promise<JobAlertRead> {
  return browserClient.createAlert(payload);
}
export function updateAlert(id: number, payload: JobAlertUpdate): Promise<JobAlertRead> {
  return browserClient.updateAlert(id, payload);
}
export function deleteAlert(id: number): Promise<void> {
  return browserClient.deleteAlert(id);
}
export function runAlertsNow(): Promise<AlertRunResponse> {
  return browserClient.runAlertsNow();
}
export function listNotifications(unreadOnly = false): Promise<NotificationRead[]> {
  return browserClient.listNotifications({ unreadOnly });
}
export async function getUnreadCount(): Promise<number> {
  return (await browserClient.getUnreadCount()).count;
}
export function markNotificationRead(id: number): Promise<NotificationRead> {
  return browserClient.markNotificationRead(id);
}
export function markAllNotificationsRead(): Promise<unknown> {
  return browserClient.markAllNotificationsRead();
}

export type { CandidateSearchHit, CandidateSearchResponse, FacetBucket, SavedSearchRead } from "@skillradar/shared";
export function searchCandidates(request: CandidateSearchRequest): Promise<CandidateSearchResponse> {
  return browserClient.searchCandidates(request);
}
export function listSavedSearches(): Promise<SavedSearchRead[]> {
  return browserClient.listSavedSearches();
}
export function createSavedSearch(name: string, request: CandidateSearchRequest): Promise<SavedSearchRead> {
  return browserClient.createSavedSearch({ name, request });
}
export function deleteSavedSearch(id: number): Promise<void> {
  return browserClient.deleteSavedSearch(id);
}

export type { InsightFilters, LearningResourceRead, SkillDemandResponse, StudyPlanCreate, StudyPlanRead };
export function getSkillDemand(options: { top_n?: number; region?: string } = {}): Promise<SkillDemandResponse> {
  return browserClient.getSkillDemand(options);
}
export function listLearningResources(filters: { skill?: string; is_free?: boolean } = {}): Promise<LearningResourceRead[]> {
  return browserClient.listLearningResources(filters);
}
export function createStudyPlan(payload: StudyPlanCreate): Promise<StudyPlanRead> {
  return browserClient.createStudyPlan(payload);
}
export function listStudyPlans(): Promise<StudyPlanRead[]> {
  return browserClient.listStudyPlans();
}
export function getStudyPlan(id: number): Promise<StudyPlanRead> {
  return browserClient.getStudyPlan(id);
}
export function deleteStudyPlan(id: number): Promise<void> {
  return browserClient.deleteStudyPlan(id);
}

// Resume tools (job seeker). Types come from the shared package; nothing is duplicated here.
export type {
  ApplicationDocumentKind,
  ApplicationDocumentPatch,
  ApplicationDocumentRead,
  ApplicationDocumentUpdated,
  AtsCheckResponse,
  CompletenessResponse,
  ResumeDocumentPatch,
  ResumeDocumentRead,
  ResumeDocumentUpdated,
  ResumeDownloadFormat,
  RewriteAcceptResponse,
  RewriteSuggestionRead,
  RewriteSuggestionsResponse,
  SpellVariant,
  SpellcheckResponse,
};
// Role families accepted by the ATS check (same list as the API's ROLE_FAMILIES).
export const ROLE_FAMILIES = [
  "Backend Engineering",
  "Platform Engineering",
  "DevOps/SRE",
  "Data Engineering",
  "MLOps/AI Platform",
  "Search/Elasticsearch/OpenSearch",
  "Security Engineering",
] as const;
export function searchJobsByKeyword(keyword: string): Promise<Job[]> {
  return browserClient.listJobs({ keyword });
}
export function checkAts(file: File | null, options: { jobId?: number; targetRole?: string; variant?: SpellVariant } = {}): Promise<AtsCheckResponse> {
  return browserClient.atsCheck(file, options);
}
export function checkSpelling(variant: SpellVariant = "en-GB"): Promise<SpellcheckResponse> {
  return browserClient.spellcheck(variant);
}
export function getResumeCompleteness(): Promise<CompletenessResponse> {
  return browserClient.getResumeCompleteness();
}
export function createResumeDocument(variant: SpellVariant = "en-GB"): Promise<ResumeDocumentRead> {
  return browserClient.createResumeDocument({ variant });
}
export function listResumeDocuments(): Promise<ResumeDocumentRead[]> {
  return browserClient.listResumeDocuments();
}
export function updateResumeDocument(id: number, payload: ResumeDocumentPatch): Promise<ResumeDocumentUpdated> {
  return browserClient.updateResumeDocument(id, payload);
}
export function deleteResumeDocument(id: number): Promise<void> {
  return browserClient.deleteResumeDocument(id);
}
export function createRewriteSuggestions(id: number, target: { jobId?: number; targetRole?: string }, useAi = false): Promise<RewriteSuggestionsResponse> {
  return browserClient.createRewriteSuggestions(id, { job_id: target.jobId ?? null, target_role: target.targetRole ?? null, use_ai: useAi });
}
export function listRewriteSuggestions(id: number): Promise<RewriteSuggestionRead[]> {
  return browserClient.listRewriteSuggestions(id);
}
export function acceptRewriteSuggestion(id: number): Promise<RewriteAcceptResponse> {
  return browserClient.acceptRewriteSuggestion(id);
}
export function rejectRewriteSuggestion(id: number): Promise<RewriteSuggestionRead> {
  return browserClient.rejectRewriteSuggestion(id);
}
export function tailorResumeDocument(id: number, jobId: number): Promise<ResumeDocumentRead> {
  return browserClient.tailorResumeDocument(id, jobId);
}
export function generateApplicationDocument(applicationId: number, kind: ApplicationDocumentKind, useAi = false): Promise<ApplicationDocumentRead> {
  return browserClient.generateApplicationDocument(applicationId, kind, useAi);
}
export function listApplicationDocuments(applicationId: number): Promise<ApplicationDocumentRead[]> {
  return browserClient.listApplicationDocuments(applicationId);
}
export function updateApplicationDocument(id: number, payload: ApplicationDocumentPatch): Promise<ApplicationDocumentUpdated> {
  return browserClient.updateApplicationDocument(id, payload);
}
// Downloads use the Authorization header (never a URL token), then a temporary object URL and anchor.
function saveBlob(blob: Blob, filename: string): void {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}
export async function downloadBlob(kind: "resume" | "application", id: number, format: ResumeDownloadFormat, filename: string): Promise<void> {
  const blob = kind === "resume" ? await browserClient.downloadResumeDocument(id, format) : await browserClient.downloadApplicationDocument(id, format);
  saveBlob(blob, `${filename}.${format}`);
}
// Interview preparation and the skill network graph.
export type { InterviewAttemptRead, InterviewPrepRead, InterviewPrepSummary, SkillNetworkFilters, SkillNetworkResponse };
export function createInterviewPrep(payload: InterviewPrepCreate): Promise<InterviewPrepRead> {
  return browserClient.createInterviewPrep(payload);
}
export function listInterviewPreps(): Promise<InterviewPrepSummary[]> {
  return browserClient.listInterviewPreps();
}
export function getInterviewPrep(id: number): Promise<InterviewPrepRead> {
  return browserClient.getInterviewPrep(id);
}
export function updateInterviewChecklist(id: number, items: ChecklistUpdateItem[]): Promise<InterviewPrepRead> {
  return browserClient.updateInterviewChecklist(id, items);
}
export function practiceInterviewAnswer(id: number, payload: PracticeRequest): Promise<InterviewAttemptRead> {
  return browserClient.practiceInterviewAnswer(id, payload);
}
export function listInterviewAttempts(id: number): Promise<InterviewAttemptRead[]> {
  return browserClient.listInterviewAttempts(id);
}
export function deleteInterviewPrep(id: number): Promise<void> {
  return browserClient.deleteInterviewPrep(id);
}
export function getSkillNetwork(filters: SkillNetworkFilters = {}): Promise<SkillNetworkResponse> {
  return browserClient.getSkillNetwork(filters);
}
// SkillRadar Agent. There is no submit call: the user approves here and applies on the employer's page.
export type {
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
  AgentRunResponse,
  ExtensionPairingCode,
  ExtensionTokenRead,
  NotificationSettingsRead,
  NotificationSettingsWrite,
  PushDeviceRead,
};
export function getAgentDashboard(): Promise<AgentDashboard> {
  return browserClient.getAgentDashboard();
}
export function getAgentQueue(status?: AgentItemStatus): Promise<AgentItemRead[]> {
  return browserClient.getAgentQueue(status);
}
export function getAgentItem(id: number): Promise<AgentItemRead> {
  return browserClient.getAgentItem(id);
}
export function getAgentActivity(limit = 20): Promise<AgentActivityRead[]> {
  return browserClient.getAgentActivity(limit);
}
export function getAgentOutcomes(): Promise<AgentOutcomes> {
  return browserClient.getAgentOutcomes();
}
export function runAgentShortlist(): Promise<AgentRunResponse> {
  return browserClient.runAgentShortlist();
}
export function updateAgentPack(id: number, payload: AgentPackPatch): Promise<AgentPackUpdated> {
  return browserClient.updateAgentPack(id, payload);
}
export function approveAgentItem(id: number): Promise<AgentItemRead> {
  return browserClient.approveAgentItem(id);
}
export function dismissAgentItem(id: number, payload: AgentDismiss): Promise<AgentItemRead> {
  return browserClient.dismissAgentItem(id, payload);
}
export function markAgentItemApplied(id: number): Promise<AgentItemRead> {
  return browserClient.markAgentItemApplied(id);
}
export function getAgentPreferences(): Promise<AgentPreferencesRead> {
  return browserClient.getAgentPreferences();
}
export function patchAgentPreferences(payload: AgentPreferencesPatch): Promise<AgentPreferencesRead> {
  return browserClient.patchAgentPreferences(payload);
}
export function getNotificationSettings(): Promise<NotificationSettingsRead> {
  return browserClient.getNotificationSettings();
}
export function putNotificationSettings(payload: NotificationSettingsWrite): Promise<NotificationSettingsRead> {
  return browserClient.putNotificationSettings(payload);
}
export function listPushDevices(): Promise<PushDeviceRead[]> {
  return browserClient.listPushDevices();
}
export function deletePushDevice(id: number): Promise<void> {
  return browserClient.deletePushDevice(id);
}
export function createExtensionPairingCode(): Promise<ExtensionPairingCode> {
  return browserClient.createExtensionPairingCode();
}
export function listExtensionTokens(): Promise<ExtensionTokenRead[]> {
  return browserClient.listExtensionTokens();
}
export function revokeExtensionToken(id: number): Promise<void> {
  return browserClient.revokeExtensionToken(id);
}
export { ApiError } from "@skillradar/shared";
