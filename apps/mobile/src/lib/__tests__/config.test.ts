import { allowRecruiterSignup, resolveApiBaseUrl, resolveSupabaseConfig } from "../config";

describe("config", () => {
  it("falls back to the local API", () => {
    expect(resolveApiBaseUrl({})).toBe("http://localhost:8000");
    expect(resolveApiBaseUrl({ EXPO_PUBLIC_API_URL: "  " })).toBe("http://localhost:8000");
  });

  it("uses EXPO_PUBLIC_API_URL without trailing slashes", () => {
    expect(resolveApiBaseUrl({ EXPO_PUBLIC_API_URL: "http://192.168.1.20:8000//" })).toBe("http://192.168.1.20:8000");
  });

  it("reads the Supabase url and anon key", () => {
    expect(resolveSupabaseConfig({})).toEqual({ url: "http://localhost:54321", anonKey: "" });
    expect(
      resolveSupabaseConfig({ EXPO_PUBLIC_SUPABASE_URL: "http://10.0.0.5:54321/", EXPO_PUBLIC_SUPABASE_ANON_KEY: "demo" }),
    ).toEqual({ url: "http://10.0.0.5:54321", anonKey: "demo" });
  });

  it("defaults read each EXPO_PUBLIC_* variable by name (Expo inlines only literal reads)", () => {
    const saved = { api: process.env.EXPO_PUBLIC_API_URL, key: process.env.EXPO_PUBLIC_SUPABASE_ANON_KEY };
    process.env.EXPO_PUBLIC_API_URL = "http://192.168.1.30:8000";
    process.env.EXPO_PUBLIC_SUPABASE_ANON_KEY = "demo-key";
    try {
      jest.isolateModules(() => {
        const config = require("../config") as typeof import("../config");
        expect(config.resolveApiBaseUrl()).toBe("http://192.168.1.30:8000");
        expect(config.resolveSupabaseConfig().anonKey).toBe("demo-key");
      });
    } finally {
      process.env.EXPO_PUBLIC_API_URL = saved.api;
      process.env.EXPO_PUBLIC_SUPABASE_ANON_KEY = saved.key;
      if (saved.api === undefined) delete process.env.EXPO_PUBLIC_API_URL;
      if (saved.key === undefined) delete process.env.EXPO_PUBLIC_SUPABASE_ANON_KEY;
    }
  });
  it("hides recruiter signup unless explicitly enabled", () => {
    expect(allowRecruiterSignup({})).toBe(false);
    expect(allowRecruiterSignup({ EXPO_PUBLIC_ALLOW_RECRUITER_SIGNUP: "false" })).toBe(false);
    expect(allowRecruiterSignup({ EXPO_PUBLIC_ALLOW_RECRUITER_SIGNUP: "true" })).toBe(true);
  });
});
