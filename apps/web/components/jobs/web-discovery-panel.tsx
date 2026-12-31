"use client";
import { ExternalLink } from "lucide-react";
import { useEffect, useState } from "react";
import { SeekerOnly } from "@/components/auth/seeker-only";
import { Card, CardTitle } from "@/components/ui/card";
import { Pill } from "@/components/ui/pill";
import { searchWebDiscovery, setWebDiscoveryEnabled, getWebDiscoverySettings, type WebDiscoverySearchResponse } from "@/lib/api";
const REASON_TEXT: Record<string, string> = {
  disabled: "Web search is off.",
  not_configured: "Web discovery is not set up yet: add a search API key in .env",
  no_profile: "Upload a resume first. Searches are built from your roles, skills and preferred places.",
  cooldown: "Please wait a minute before searching again.",
  user_limit: "You have used today's web searches. Try again tomorrow.",
  budget_exhausted: "The shared daily web search budget is used up. Local results are not affected. Try again tomorrow.",
  monthly_budget_exhausted: "The shared monthly web search budget is used up. Local results are not affected. Try again next month.",
  provider_backoff: "The search provider asked us to slow down. Try again in a few minutes. Local results are not affected.",
  unavailable: "Web search is temporarily unavailable. Local results are not affected.",
  provider_error: "The search provider did not answer. Local results are not affected.",
};
export function WebDiscoveryPanel() {
  return (
    <SeekerOnly>
      <Panel />
    </SeekerOnly>
  );
}
function Panel() {
  const [enabled, setEnabled] = useState(false);
  const [loaded, setLoaded] = useState(false);
  const [busy, setBusy] = useState(false);
  const [result, setResult] = useState<WebDiscoverySearchResponse | null>(null);
  const [error, setError] = useState<string | null>(null);
  async function run() {
    setBusy(true);
    setError(null);
    try {
      setResult(await searchWebDiscovery());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Web search failed.");
    } finally {
      setBusy(false);
    }
  }
  useEffect(() => {
    getWebDiscoverySettings().then(
      (settings) => {
        setEnabled(settings.enabled);
        setLoaded(true);
        if (settings.enabled) void run();
      },
      () => setLoaded(true),
    );
  }, []);
  async function toggle(next: boolean) {
    setError(null);
    try {
      const settings = await setWebDiscoveryEnabled(next);
      setEnabled(settings.enabled);
      if (settings.enabled) await run();
      else setResult(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save the setting.");
    }
  }
  const message = result?.reason ? (REASON_TEXT[result.reason] ?? result.reason) : null;
  return (
    <Card data-testid="web-discovery">
      <CardTitle>From the wider web</CardTitle>
      <label className="mt-3 flex items-start gap-2 text-sm">
        <input type="checkbox" checked={enabled} disabled={!loaded || busy} onChange={(event) => void toggle(event.target.checked)} />
        <span>
          Also search the wider web
          <span className="block text-xs text-muted-foreground">Off by default. Only role names, generic skills, city or country and seniority are sent to the search provider. Your resume text, name and employers are never sent.</span>
        </span>
      </label>
      {error ? <p role="alert" className="mt-3 text-sm font-medium text-danger">{error}</p> : null}
      {enabled && busy ? <p className="mt-3 text-sm text-muted-foreground">Searching…</p> : null}
      {enabled && message ? <p role="status" className="mt-3 text-sm text-muted-foreground">{message}</p> : null}
      {enabled && result && result.queries.length > 0 ? (
        <div className="mt-3 text-sm" data-testid="web-queries">
          <p className="font-medium">We searched for:</p>
          <ul className="list-disc pl-5 text-muted-foreground">
            {result.queries.map((query) => <li key={query}>{query}</li>)}
          </ul>
        </div>
      ) : null}
      {enabled && result && result.items.length > 0 ? (
        <ul className="mt-4 space-y-3" data-testid="web-items">
          {result.items.map((item) => (
            <li key={item.url} className="rounded-lg border p-3">
              <div className="flex flex-wrap items-center gap-2">
                <a href={item.url} target="_blank" rel="noopener noreferrer nofollow" className="inline-flex items-center gap-1 font-medium text-primary hover:underline">
                  {item.title}
                  <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
                </a>
                <Pill tone="warning">Not verified by SkillRadar, no fit score</Pill>
              </div>
              <p className="text-xs text-muted-foreground">{item.domain}</p>
              {item.snippet ? <p className="mt-1 text-sm text-muted-foreground">{item.snippet}</p> : null}
            </li>
          ))}
        </ul>
      ) : null}
      {enabled && result && !result.reason && !busy && result.items.length === 0 ? <p className="mt-3 text-sm text-muted-foreground">No links found for these searches.</p> : null}
      {enabled && result?.budget ? (
        <p className="mt-3 text-xs text-muted-foreground">Your searches today: {result.budget.user_used ?? 0} of {result.budget.user_limit}.</p>
      ) : null}
    </Card>
  );
}
