import {
  createApiClient,
  type AlertCriteria,
  type AlertRunResponse,
  type ApplicationDetail,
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
  type JobRead,
  type JobRecommendationRead,
  type JobRecommendationResponse as SharedJobRecommendationResponse,
  type JobSkillRead,
  type ResumeAnalyseResponse as SharedResumeAnalyseResponse,
  type ResumeProfileRead,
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
  source: "greenhouse" | "lever" | "remoteok" | "global_banks_watchlist" | "mock_linkedin" | "mock_indeed";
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

export async function getJob(id: string): Promise<Job | null> {
  const response = await fetch(`${SERVER_API_URL}/jobs/${id}`, { next: { revalidate: 0 } });
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`API request failed: ${response.status}`);
  return response.json();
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
