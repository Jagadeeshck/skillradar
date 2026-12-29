type Env = Record<string, string | undefined>;

const DEFAULT_API_URL = "http://localhost:8000";
const DEFAULT_SUPABASE_URL = "http://localhost:54321";

// Expo only inlines literal `process.env.EXPO_PUBLIC_*` reads into the bundle; `process.env` as an object is empty
// at runtime, so the defaults below read each variable by name.
const PUBLIC_ENV: Env = {
  EXPO_PUBLIC_API_URL: process.env.EXPO_PUBLIC_API_URL,
  EXPO_PUBLIC_SUPABASE_URL: process.env.EXPO_PUBLIC_SUPABASE_URL,
  EXPO_PUBLIC_SUPABASE_ANON_KEY: process.env.EXPO_PUBLIC_SUPABASE_ANON_KEY,
  EXPO_PUBLIC_ALLOW_RECRUITER_SIGNUP: process.env.EXPO_PUBLIC_ALLOW_RECRUITER_SIGNUP,
};
function clean(value: string | undefined): string | undefined {
  const trimmed = value?.trim().replace(/\/+$/, "");
  return trimmed ? trimmed : undefined;
}

/** EXPO_PUBLIC_API_URL, or the local API. Use the LAN IP of your computer on a physical device. */
export function resolveApiBaseUrl(env: Env = PUBLIC_ENV): string {
  return clean(env.EXPO_PUBLIC_API_URL) ?? DEFAULT_API_URL;
}

export function resolveSupabaseConfig(env: Env = PUBLIC_ENV): { url: string; anonKey: string } {
  return {
    url: clean(env.EXPO_PUBLIC_SUPABASE_URL) ?? DEFAULT_SUPABASE_URL,
    anonKey: env.EXPO_PUBLIC_SUPABASE_ANON_KEY?.trim() ?? "",
  };
}

/** EXPO_PUBLIC_ALLOW_RECRUITER_SIGNUP === "true" shows the recruiter option on signup (default off). */
export function allowRecruiterSignup(env: Env = PUBLIC_ENV): boolean {
  return env.EXPO_PUBLIC_ALLOW_RECRUITER_SIGNUP?.trim() === "true";
}
