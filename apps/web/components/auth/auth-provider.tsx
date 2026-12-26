"use client";

import { ApiError, createApiClient, type UserRead } from "@skillradar/shared";
import type { Session } from "@supabase/supabase-js";
import { useRouter } from "next/navigation";
import { createContext, useCallback, useContext, useEffect, useMemo, useState } from "react";
import { BROWSER_API_URL } from "@/lib/api";
import type { Role } from "@/lib/nav";
import { getSupabaseBrowserClient } from "@/lib/supabase/client";

type AuthState = {
  loading: boolean;
  session: Session | null;
  profile: UserRead | null;
  role: Role | null;
  notRegistered: boolean;
  refreshProfile: () => Promise<void>;
  signOut: () => Promise<void>;
};

const AuthContext = createContext<AuthState | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const router = useRouter();
  const [loading, setLoading] = useState(true);
  const [session, setSession] = useState<Session | null>(null);
  const [profile, setProfile] = useState<UserRead | null>(null);
  const [notRegistered, setNotRegistered] = useState(false);

  const loadProfile = useCallback(async (current: Session | null) => {
    if (!current) {
      setProfile(null);
      setNotRegistered(false);
      return;
    }
    const api = createApiClient({ baseUrl: BROWSER_API_URL, getAccessToken: () => current.access_token });
    try {
      setProfile(await api.getMe());
      setNotRegistered(false);
    } catch (error) {
      setProfile(null);
      setNotRegistered(error instanceof ApiError && error.status === 404);
    }
  }, []);

  useEffect(() => {
    const supabase = getSupabaseBrowserClient();
    let active = true;
    supabase.auth.getSession().then(async ({ data }) => {
      if (!active) return;
      setSession(data.session);
      await loadProfile(data.session);
      if (active) setLoading(false);
    });
    const { data: subscription } = supabase.auth.onAuthStateChange((_event, next) => {
      setSession(next);
      void loadProfile(next);
    });
    return () => {
      active = false;
      subscription.subscription.unsubscribe();
    };
  }, [loadProfile]);

  // A signed-in user without a users row must finish registration first.
  useEffect(() => {
    if (!loading && notRegistered && window.location.pathname !== "/complete-registration") {
      router.replace("/complete-registration");
    }
  }, [loading, notRegistered, router]);

  const value = useMemo<AuthState>(
    () => ({
      loading,
      session,
      profile,
      role: profile?.role ?? null,
      notRegistered,
      refreshProfile: () => loadProfile(session),
      signOut: async () => {
        await getSupabaseBrowserClient().auth.signOut();
        setSession(null);
        setProfile(null);
        router.replace("/login");
        router.refresh();
      },
    }),
    [loading, session, profile, notRegistered, loadProfile, router],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthState {
  const context = useContext(AuthContext);
  if (!context) throw new Error("useAuth must be used inside AuthProvider");
  return context;
}

export function registrationErrorMessage(error: unknown): string {
  if (error instanceof ApiError) {
    const detail = (error.body as { detail?: unknown } | undefined)?.detail;
    if (error.status === 403 && detail === "recruiter_signup_disabled") {
      return "Recruiter sign-up is disabled on this server. Register as a job seeker instead.";
    }
    if (error.status === 409) return "This account is already registered. Sign in instead.";
    return `Registration failed (${error.status}).`;
  }
  return "Registration failed.";
}
