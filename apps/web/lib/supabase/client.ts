import { createBrowserClient } from "@supabase/ssr";
import type { SupabaseClient } from "@supabase/supabase-js";
import { SUPABASE_ANON_KEY, SUPABASE_BROWSER_URL, SUPABASE_COOKIE_NAME } from "./config";

let client: SupabaseClient | null = null;

export function getSupabaseBrowserClient(): SupabaseClient {
  client ??= createBrowserClient(SUPABASE_BROWSER_URL, SUPABASE_ANON_KEY, {
    cookieOptions: { name: SUPABASE_COOKIE_NAME },
  });
  return client;
}

export async function getBrowserAccessToken(): Promise<string | null> {
  const { data } = await getSupabaseBrowserClient().auth.getSession();
  return data.session?.access_token ?? null;
}
