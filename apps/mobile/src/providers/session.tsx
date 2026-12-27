import type { Session } from "@supabase/supabase-js";
import { ApiError, type UserRead } from "@skillradar/shared";
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api } from "../lib/api";
import { unregisterPush } from "../lib/push";
import { supabase } from "../lib/supabase";

type SessionState = {
  loading: boolean;
  session: Session | null;
  /** Row from our users table; null until the user has registered a role. */
  profile: UserRead | null;
  refreshProfile: () => Promise<void>;
  signOut: () => Promise<void>;
};

const SessionContext = createContext<SessionState | null>(null);

export function SessionProvider({ children }: { children: ReactNode }) {
  const [session, setSession] = useState<Session | null>(null);
  const [profile, setProfile] = useState<UserRead | null>(null);
  const [loading, setLoading] = useState(true);

  const loadProfile = useCallback(async (active: Session | null) => {
    if (!active) {
      setProfile(null);
      return;
    }
    try {
      setProfile(await api.getMe());
    } catch (error) {
      if (!(error instanceof ApiError && error.status === 404)) console.warn("Could not load profile");
      setProfile(null);
    }
  }, []);

  useEffect(() => {
    let cancelled = false;
    supabase.auth.getSession().then(async ({ data }) => {
      await loadProfile(data.session);
      if (cancelled) return;
      setSession(data.session);
      setLoading(false);
    });
    const { data: listener } = supabase.auth.onAuthStateChange((_event, next) => {
      setSession(next);
      // Defer: calling supabase from inside this callback can deadlock.
      setTimeout(() => void loadProfile(next), 0);
    });
    return () => {
      cancelled = true;
      listener.subscription.unsubscribe();
    };
  }, [loadProfile]);

  const value = useMemo<SessionState>(
    () => ({
      loading,
      session,
      profile,
      refreshProfile: () => loadProfile(session),
      signOut: async () => {
        // Remove this phone from push while the access token is still valid.
        await unregisterPush(api);
        await supabase.auth.signOut();
      },
    }),
    [loading, session, profile, loadProfile],
  );

  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession(): SessionState {
  const value = useContext(SessionContext);
  if (!value) throw new Error("useSession must be used inside SessionProvider");
  return value;
}
