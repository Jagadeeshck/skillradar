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

export type DashboardStats = {
  total_jobs: number;
  core_tech_roles: number;
  remote_jobs: number;
  top_hiring_companies: { company: string; job_count: number }[];
  jobs_by_role_family: { role_family: string; job_count: number }[];
};

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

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
  const response = await fetch(`${API_URL}/jobs/${id}`, { next: { revalidate: 0 } });
  if (response.status === 404) return null;
  if (!response.ok) throw new Error(`API request failed: ${response.status}`);
  return response.json();
}

export async function getDashboardStats(): Promise<DashboardStats> {
  return fetchJson<DashboardStats>("/dashboard/stats");
}

async function fetchJson<T>(path: string): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, { next: { revalidate: 0 } });
  if (!response.ok) throw new Error(`API request failed: ${response.status}`);
  return response.json();
}
