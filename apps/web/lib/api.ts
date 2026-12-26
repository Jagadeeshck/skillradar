import {
  createApiClient,
  type JobRead,
  type JobRecommendationRead,
  type JobRecommendationResponse as SharedJobRecommendationResponse,
  type JobSkillRead,
  type ResumeAnalyseResponse as SharedResumeAnalyseResponse,
  type ResumeProfileRead,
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


export type IngestionRun = {
  id: number;
  source: string;
  status: string;
  started_at: string | null;
  completed_at: string | null;
  jobs_found: number;
  jobs_created: number;
  jobs_updated: number;
  error_message: string | null;
};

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

export async function seedSampleJobs(): Promise<SeedJobsResponse> {
  const response = await fetch(`${BROWSER_API_URL}/seed`, {
    method: "POST",
  });
  if (!response.ok) throw new Error(`Sample job seeding failed: ${response.status}`);
  return response.json();
}

export async function getIngestionRuns(): Promise<IngestionRun[]> {
  return fetchJson<IngestionRun[]>("/ingestion/runs");
}

export async function createIngestionRun(payload: IngestionRunCreatePayload): Promise<IngestionRun> {
  const response = await fetch(`${BROWSER_API_URL}/ingestion/runs`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!response.ok) throw new Error(`Ingestion run failed: ${response.status}`);
  return response.json();
}
