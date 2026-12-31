"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { createApiClient, type SignupRole } from "@skillradar/shared";
import { FormMessage } from "@/components/auth/form-message";
import { useAuth, registrationErrorMessage } from "@/components/auth/auth-provider";
import { BROWSER_API_URL } from "@/lib/api";
import { getBrowserAccessToken, getSupabaseBrowserClient } from "@/lib/supabase/client";

const inputClass = "mt-1 block w-full rounded-lg border bg-background p-2 text-sm";
const buttonClass = "w-full rounded-lg bg-primary px-4 py-2 text-sm font-semibold text-primary-foreground transition hover:brightness-110 disabled:opacity-60";

function safeNext(next: string | null): string | null {
  return next && next.startsWith("/") && !next.startsWith("//") ? next : null;
}
/** Job seekers land on their career graph; recruiters and admins keep the dashboard. A `next` parameter always wins. */
async function landingPath(next: string | null): Promise<string> {
  const requested = safeNext(next);
  if (requested) return requested;
  try {
    const api = createApiClient({ baseUrl: BROWSER_API_URL, getAccessToken: getBrowserAccessToken });
    return (await api.getMe()).role === "job_seeker" ? "/career" : "/dashboard";
  } catch {
    return "/dashboard";
  }
}

async function register(role: SignupRole, displayName: string) {
  const api = createApiClient({ baseUrl: BROWSER_API_URL, getAccessToken: getBrowserAccessToken });
  return api.registerMe({ role, display_name: displayName || null });
}

export function LoginForm({ next }: { next: string | null }) {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const { error: signInError } = await getSupabaseBrowserClient().auth.signInWithPassword({ email, password });
    setBusy(false);
    if (signInError) {
      setError(signInError.message);
      return;
    }
    router.replace(await landingPath(next));
    router.refresh();
  }

  return (
    <form onSubmit={onSubmit} className="space-y-4">
      <label className="block text-sm font-medium">Email
        <input className={inputClass} type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />
      </label>
      <label className="block text-sm font-medium">Password
        <input className={inputClass} type="password" required autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
      </label>
      {error ? <FormMessage kind="error">{error}</FormMessage> : null}
      <button className={buttonClass} disabled={busy}>{busy ? "Signing in…" : "Sign in"}</button>
      <p className="text-sm text-muted-foreground">No account? <Link className="font-semibold text-primary hover:underline" href="/signup">Sign up</Link></p>
    </form>
  );
}

// Recruiter access is granted by an administrator unless self-signup is switched on for this deployment.
const ALLOW_RECRUITER_SIGNUP = process.env.NEXT_PUBLIC_ALLOW_RECRUITER_SIGNUP === "true";

function RolePicker({ role, onChange }: { role: SignupRole; onChange: (role: SignupRole) => void }) {
  const options = ALLOW_RECRUITER_SIGNUP ? (["job_seeker", "recruiter"] as const) : (["job_seeker"] as const);
  return (
    <fieldset className="space-y-2">
      <legend className="text-sm font-medium">I am a</legend>
      {options.map((value) => (
        <label key={value} className="flex items-center gap-2 text-sm">
          <input type="radio" name="role" value={value} checked={role === value} onChange={() => onChange(value)} />
          {value === "job_seeker" ? "Job seeker" : "Recruiter"}
        </label>
      ))}
      {!ALLOW_RECRUITER_SIGNUP ? <p className="text-xs text-muted-foreground">Recruiter access is granted by an administrator.</p> : null}
    </fieldset>
  );
}

export function SignupForm() {
  const router = useRouter();
  const { refreshProfile } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [role, setRole] = useState<SignupRole>("job_seeker");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    setNotice(null);
    try {
      const { data, error: signUpError } = await getSupabaseBrowserClient().auth.signUp({ email, password });
      if (signUpError) {
        setError(signUpError.message);
        return;
      }
      if (!data.session) {
        setNotice("Check your email to confirm the account, then sign in. You will finish registration after signing in.");
        return;
      }
      try {
        await register(role, displayName);
      } catch (registerError) {
        // The Supabase account exists; the user can retry from /complete-registration.
        setError(registrationErrorMessage(registerError));
        router.replace("/complete-registration");
        return;
      }
      await refreshProfile();
      router.replace(role === "recruiter" ? "/jobs" : "/career");
      router.refresh();
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className="space-y-4">
      <label className="block text-sm font-medium">Display name (optional)
        <input className={inputClass} type="text" autoComplete="nickname" value={displayName} onChange={(e) => setDisplayName(e.target.value)} />
      </label>
      <label className="block text-sm font-medium">Email
        <input className={inputClass} type="email" required autoComplete="email" value={email} onChange={(e) => setEmail(e.target.value)} />
      </label>
      <label className="block text-sm font-medium">Password
        <input className={inputClass} type="password" required minLength={8} autoComplete="new-password" value={password} onChange={(e) => setPassword(e.target.value)} />
      </label>
      <RolePicker role={role} onChange={setRole} />
      {error ? <FormMessage kind="error">{error}</FormMessage> : null}
      {notice ? <FormMessage kind="success">{notice}</FormMessage> : null}
      <button className={buttonClass} disabled={busy}>{busy ? "Creating account…" : "Sign up"}</button>
      <p className="text-sm text-muted-foreground">Already registered? <Link className="font-semibold text-primary hover:underline" href="/login">Sign in</Link></p>
    </form>
  );
}

export function CompleteRegistrationForm() {
  const router = useRouter();
  const { session, loading, profile, refreshProfile } = useAuth();
  const [displayName, setDisplayName] = useState("");
  const [role, setRole] = useState<SignupRole>("job_seeker");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  if (!loading && !session) {
    return <p className="text-sm">Sign in first. <Link className="font-semibold text-primary hover:underline" href="/login">Go to sign in</Link></p>;
  }
  if (profile) {
    return <p className="text-sm">Already registered as {profile.role === "recruiter" ? "a recruiter" : profile.role === "admin" ? "an administrator" : "a job seeker"}. <Link className="font-semibold text-primary hover:underline" href="/dashboard">Continue</Link></p>;
  }

  async function onSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await register(role, displayName);
      await refreshProfile();
      router.replace(role === "recruiter" ? "/jobs" : "/career");
    } catch (registerError) {
      setError(registrationErrorMessage(registerError));
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={onSubmit} className="space-y-4">
      <label className="block text-sm font-medium">Display name (optional)
        <input className={inputClass} type="text" value={displayName} onChange={(e) => setDisplayName(e.target.value)} />
      </label>
      <RolePicker role={role} onChange={setRole} />
      {error ? <FormMessage kind="error">{error}</FormMessage> : null}
      <button className={buttonClass} disabled={busy || loading}>{busy ? "Saving…" : "Complete registration"}</button>
    </form>
  );
}
