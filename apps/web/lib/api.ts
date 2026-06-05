export type JobSkill = {
  id: number;
  confidence: number;
  evidence_text: string | null;
  is_required: boolean;
  is_core: boolean;
  skill: { id: number; name: string; category: string | null };
};

export type Job = {
  id: number;
  title: string;
  description: string;
  city: string | null;
  country: string | null;
  remote_policy: string | null;
  role_family: string | null;
  skillradar_score: number;
  posted_date: string | null;
  apply_url: string | null;
  company: { id: number; name: string } | null;
  skills: JobSkill[];
};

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

export type DashboardStats = {
  total_jobs: number;
  open_jobs: number;
  core_tech_roles: number;
  remote_jobs: number;
  top_hiring_companies: { company: string; job_count: number }[];
  jobs_by_role_family: { role_family: string; job_count: number }[];
};

const SERVER_API_URL =
  process.env.API_INTERNAL_URL ??
  process.env.NEXT_PUBLIC_API_URL ??
  "http://localhost:8000";

const BROWSER_API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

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

export type ResumeProfile = {
  id: number;
  original_filename: string | null;
  extracted_text: string | null;
  summary: string | null;
  seniority: string | null;
  target_roles: string[];
  extracted_skills: string[];
  created_at: string;
};

export type ResumeAnalyseResponse = {
  profile: ResumeProfile;
  summary: string;
  extracted_skills: string[];
  seniority: string | null;
  target_roles: string[];
  message: string;
};

export type JobRecommendation = {
  id: number;
  resume_profile_id: number;
  job_id: number;
  match_score: number;
  match_summary: string | null;
  missing_skills: string[];
  recommended_actions: string[];
  created_at: string;
  job: Job | null;
};

export type JobRecommendationResponse = {
  recommendations: JobRecommendation[];
  message: string;
};

export type SeedJobsResponse = Job[];

export async function analyseResume(file: File): Promise<ResumeAnalyseResponse> {
  const formData = new FormData();
  formData.set("file", file);
  const response = await fetch(`${BROWSER_API_URL}/resume/analyse`, {
    method: "POST",
    body: formData,
  });
  if (!response.ok) throw new Error(`Resume analysis failed: ${response.status}`);
  return response.json();
}

export async function getJobRecommendations(resumeProfileId: number): Promise<JobRecommendationResponse> {
  const response = await fetch(`${BROWSER_API_URL}/recommendations/jobs`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ resume_profile_id: resumeProfileId }),
  });
  if (!response.ok) throw new Error(`Job recommendations failed: ${response.status}`);
  return response.json();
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
