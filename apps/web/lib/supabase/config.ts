// The cookie name is fixed because @supabase/ssr derives the default from the Supabase URL host,
// and the server may reach Supabase through a different host (SUPABASE_INTERNAL_URL in Docker).
export const SUPABASE_COOKIE_NAME = "sb-skillradar-auth-token";

export const SUPABASE_BROWSER_URL = process.env.NEXT_PUBLIC_SUPABASE_URL ?? "http://localhost:54321";
export const SUPABASE_ANON_KEY = process.env.NEXT_PUBLIC_SUPABASE_ANON_KEY ?? "";
export const SUPABASE_SERVER_URL = process.env.SUPABASE_INTERNAL_URL ?? SUPABASE_BROWSER_URL;
