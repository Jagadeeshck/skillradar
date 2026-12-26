import { createApiClient } from "@skillradar/shared";
import { resolveApiBaseUrl } from "./config";
import { supabase } from "./supabase";

export const api = createApiClient({
  baseUrl: resolveApiBaseUrl(),
  getAccessToken: async () => (await supabase.auth.getSession()).data.session?.access_token ?? null,
});
