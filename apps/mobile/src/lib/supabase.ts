import "react-native-url-polyfill/auto";
import * as SecureStore from "expo-secure-store";
import { createClient } from "@supabase/supabase-js";
import { resolveSupabaseConfig } from "./config";
import { createChunkedStorage } from "./secure-storage";

const { url, anonKey } = resolveSupabaseConfig();

export const supabase = createClient(url, anonKey, {
  auth: {
    storage: createChunkedStorage(SecureStore),
    storageKey: "sb-skillradar-auth-token",
    autoRefreshToken: true,
    persistSession: true,
    detectSessionInUrl: false,
  },
});
