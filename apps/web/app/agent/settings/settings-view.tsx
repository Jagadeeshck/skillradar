"use client";

import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { Card, CardTitle } from "@/components/ui/card";
import {
  createExtensionPairingCode,
  deletePushDevice,
  getAgentPreferences,
  getNotificationSettings,
  listExtensionTokens,
  listPushDevices,
  patchAgentPreferences,
  putNotificationSettings,
  revokeExtensionToken,
  type AgentPreferencesRead,
  type ExtensionPairingCode,
  type ExtensionTokenRead,
  type NotificationSettingsRead,
  type PushDeviceRead,
} from "@/lib/api";
import { errorMessage } from "@/lib/agent";
import {
  NOTIFICATION_KIND_LABELS,
  formatCountdown,
  formatList,
  formatRightToWork,
  parseList,
  parseRightToWork,
  secondsLeft,
  toTimeInput,
} from "@/lib/agent-settings";

const WORK_MODES = ["remote", "hybrid", "onsite"] as const;
const EMPLOYMENT_TYPES = ["permanent", "contract", "freelance", "part_time", "internship"] as const;
const SENIORITY = ["Graduate", "Junior", "Mid", "Senior", "Lead", "Principal", "Architect"] as const;

function toggle<T extends string>(values: T[], value: T): T[] {
  return values.includes(value) ? values.filter((v) => v !== value) : [...values, value];
}

function PreferencesCard() {
  const [prefs, setPrefs] = useState<AgentPreferencesRead | null>(null);
  const [text, setText] = useState({ titles: "", role_families: "", countries: "", cities: "", include: "", avoid: "", links: "", rtw: "" });
  const [floor, setFloor] = useState("");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const fill = useCallback((p: AgentPreferencesRead) => {
    setPrefs(p);
    setFloor(p.salary_floor === null ? "" : String(p.salary_floor));
    setText({
      titles: formatList(p.titles),
      role_families: formatList(p.role_families),
      countries: formatList(p.countries),
      cities: formatList(p.cities),
      include: formatList(p.include_companies),
      avoid: formatList(p.avoid_companies),
      links: (p.profile_answers.links ?? []).join("\n"),
      rtw: formatRightToWork(p.profile_answers.right_to_work as Record<string, string>),
    });
  }, []);

  useEffect(() => {
    getAgentPreferences().then(fill, (err) => setError(errorMessage(err, "Could not load preferences.")));
  }, [fill]);

  if (!prefs) return <Card>{error ? <p className="text-sm font-medium text-red-600">{error}</p> : <p className="text-sm text-muted-foreground">Loading…</p>}</Card>;

  async function save(event: React.FormEvent) {
    event.preventDefault();
    if (!prefs) return;
    setError(null);
    setMessage(null);
    try {
      const updated = await patchAgentPreferences({
        enabled: prefs.enabled,
        titles: parseList(text.titles),
        role_families: parseList(text.role_families),
        countries: parseList(text.countries).map((c) => c.toUpperCase()),
        cities: parseList(text.cities),
        work_modes: prefs.work_modes as ("remote" | "hybrid" | "onsite")[],
        employment_types: prefs.employment_types as (typeof EMPLOYMENT_TYPES)[number][],
        seniority: prefs.seniority as (typeof SENIORITY)[number][],
        include_companies: parseList(text.include),
        avoid_companies: parseList(text.avoid),
        salary_floor: floor.trim() === "" ? null : Number(floor),
        currency: prefs.currency,
        needs_sponsorship: prefs.needs_sponsorship,
        shortlist_size: prefs.shortlist_size,
        timezone: prefs.timezone,
        use_ai: prefs.use_ai,
        followup_days: prefs.followup_days,
        profile_answers: {
          ...prefs.profile_answers,
          right_to_work: parseRightToWork(text.rtw),
          links: text.links.split("\n").map((l) => l.trim()).filter(Boolean),
        },
      });
      fill(updated);
      setMessage("Preferences saved.");
    } catch (err) {
      setError(errorMessage(err, "Could not save preferences."));
    }
  }

  const set = <K extends keyof AgentPreferencesRead>(key: K, value: AgentPreferencesRead[K]) => setPrefs({ ...prefs, [key]: value });
  const input = "mt-1 w-full rounded-lg border p-2";
  const answers = prefs.profile_answers;

  return (
    <Card>
      <CardTitle>Preferences</CardTitle>
      <p className="mt-1 text-sm text-muted-foreground">Leave a list empty for no limit. Separate values with commas.</p>
      <form onSubmit={save} className="mt-4 space-y-4 text-sm">
        <label className="flex items-center gap-2"><input type="checkbox" checked={prefs.enabled} onChange={(e) => set("enabled", e.target.checked)} /> Agent turned on</label>
        <div className="grid gap-3 md:grid-cols-2">
          <label><span className="font-medium">Job titles</span><input className={input} value={text.titles} onChange={(e) => setText({ ...text, titles: e.target.value })} /></label>
          <label><span className="font-medium">Role families</span><input className={input} value={text.role_families} onChange={(e) => setText({ ...text, role_families: e.target.value })} placeholder="Data Engineering, Backend Engineering" /></label>
          <label><span className="font-medium">Countries (two-letter codes)</span><input className={input} value={text.countries} onChange={(e) => setText({ ...text, countries: e.target.value })} placeholder="GB, IE" /></label>
          <label><span className="font-medium">Cities</span><input className={input} value={text.cities} onChange={(e) => setText({ ...text, cities: e.target.value })} /></label>
          <label><span className="font-medium">Preferred companies</span><input className={input} value={text.include} onChange={(e) => setText({ ...text, include: e.target.value })} /></label>
          <label><span className="font-medium">Companies to avoid</span><input className={input} value={text.avoid} onChange={(e) => setText({ ...text, avoid: e.target.value })} /></label>
          <label><span className="font-medium">Minimum yearly salary</span><input className={input} type="number" min={0} value={floor} onChange={(e) => setFloor(e.target.value)} /></label>
          <label><span className="font-medium">Currency</span><input className={input} value={prefs.currency} maxLength={3} onChange={(e) => set("currency", e.target.value.toUpperCase())} /></label>
          <label><span className="font-medium">Jobs per day (1 to 10)</span><input className={input} type="number" min={1} max={10} value={prefs.shortlist_size} onChange={(e) => set("shortlist_size", Number(e.target.value))} /></label>
          <label><span className="font-medium">Follow-up reminder after (days)</span><input className={input} type="number" min={1} max={60} value={prefs.followup_days} onChange={(e) => set("followup_days", Number(e.target.value))} /></label>
          <label><span className="font-medium">Time zone</span><input className={input} value={prefs.timezone} onChange={(e) => set("timezone", e.target.value)} /></label>
        </div>
        <fieldset className="flex flex-wrap gap-4"><legend className="font-medium">Work mode</legend>
          {WORK_MODES.map((m) => <label key={m} className="flex items-center gap-1 capitalize"><input type="checkbox" checked={prefs.work_modes.includes(m)} onChange={() => set("work_modes", toggle(prefs.work_modes as string[], m))} /> {m}</label>)}
        </fieldset>
        <fieldset className="flex flex-wrap gap-4"><legend className="font-medium">Employment type</legend>
          {EMPLOYMENT_TYPES.map((m) => <label key={m} className="flex items-center gap-1"><input type="checkbox" checked={prefs.employment_types.includes(m)} onChange={() => set("employment_types", toggle(prefs.employment_types as string[], m))} /> {m.replace("_", " ")}</label>)}
        </fieldset>
        <fieldset className="flex flex-wrap gap-4"><legend className="font-medium">Seniority</legend>
          {SENIORITY.map((m) => <label key={m} className="flex items-center gap-1"><input type="checkbox" checked={prefs.seniority.includes(m)} onChange={() => set("seniority", toggle(prefs.seniority as string[], m))} /> {m}</label>)}
        </fieldset>
        <label className="flex items-center gap-2"><input type="checkbox" checked={prefs.needs_sponsorship} onChange={(e) => set("needs_sponsorship", e.target.checked)} /> I need visa sponsorship</label>
        <label className="flex items-center gap-2"><input type="checkbox" checked={prefs.use_ai} onChange={(e) => set("use_ai", e.target.checked)} /> Allow AI when I regenerate a pack (local model first; off by default)</label>
        <div className="space-y-3 border-t pt-4">
          <p className="font-medium">Profile answers</p>
          <p className="text-muted-foreground">Used to answer screening questions. If a fact is missing here, the agent leaves the answer blank for you.</p>
          <label className="block"><span className="font-medium">Right to work, one per line as GB: your answer</span><textarea className={input} rows={3} value={text.rtw} onChange={(e) => setText({ ...text, rtw: e.target.value })} /></label>
          <div className="grid gap-3 md:grid-cols-2">
            <label><span className="font-medium">Notice period</span><input className={input} value={answers.notice_period ?? ""} onChange={(e) => set("profile_answers", { ...answers, notice_period: e.target.value || null })} /></label>
            <label><span className="font-medium">Earliest start</span><input className={input} value={answers.earliest_start ?? ""} onChange={(e) => set("profile_answers", { ...answers, earliest_start: e.target.value || null })} /></label>
            <label><span className="font-medium">Salary expectation note</span><input className={input} maxLength={200} value={answers.salary_expectation_note ?? ""} onChange={(e) => set("profile_answers", { ...answers, salary_expectation_note: e.target.value || null })} /></label>
            <label><span className="font-medium">Willing to relocate</span>
              <select className={`${input} bg-white`} value={answers.willing_to_relocate === null ? "" : String(answers.willing_to_relocate)} onChange={(e) => set("profile_answers", { ...answers, willing_to_relocate: e.target.value === "" ? null : e.target.value === "true" })}>
                <option value="">Not set</option><option value="true">Yes</option><option value="false">No</option>
              </select>
            </label>
          </div>
          <label className="block"><span className="font-medium">Links (one per line)</span><textarea className={input} rows={2} value={text.links} onChange={(e) => setText({ ...text, links: e.target.value })} /></label>
        </div>
        {error ? <p role="alert" className="font-medium text-red-600">{error}</p> : null}
        {message ? <p className="font-medium text-emerald-700">{message}</p> : null}
        <button type="submit" className="rounded-lg bg-primary px-4 py-2 font-semibold text-primary-foreground">Save preferences</button>
      </form>
    </Card>
  );
}

function NotificationsCard() {
  const [settings, setSettings] = useState<NotificationSettingsRead | null>(null);
  const [devices, setDevices] = useState<PushDeviceRead[]>([]);
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getNotificationSettings().then(setSettings, (err) => setError(errorMessage(err, "Could not load notification settings.")));
    listPushDevices().then(setDevices, () => undefined);
  }, []);

  if (!settings) return <Card>{error ? <p className="text-sm font-medium text-red-600">{error}</p> : <p className="text-sm text-muted-foreground">Loading…</p>}</Card>;

  async function save(event: React.FormEvent) {
    event.preventDefault();
    if (!settings) return;
    setError(null);
    setMessage(null);
    try {
      setSettings(await putNotificationSettings(settings));
      setMessage("Notification settings saved.");
    } catch (err) {
      setError(errorMessage(err, "Could not save notification settings."));
    }
  }

  async function revoke(device: PushDeviceRead) {
    setError(null);
    try {
      await deletePushDevice(device.id);
      setDevices((current) => current.filter((d) => d.id !== device.id));
    } catch (err) {
      setError(errorMessage(err, "Could not remove the device."));
    }
  }

  const set = (patch: Partial<NotificationSettingsRead>) => setSettings({ ...settings, ...patch });

  return (
    <Card>
      <CardTitle>Notifications</CardTitle>
      <form onSubmit={save} className="mt-4 space-y-3 text-sm">
        <label className="flex items-center gap-2"><input type="checkbox" checked={settings.in_app_enabled} onChange={(e) => set({ in_app_enabled: e.target.checked })} /> In-app notifications</label>
        <label className="flex items-center gap-2"><input type="checkbox" checked={settings.push_enabled} onChange={(e) => set({ push_enabled: e.target.checked })} /> Push notifications on my phone</label>
        <fieldset className="space-y-1"><legend className="font-medium">Send me</legend>
          {Object.entries(NOTIFICATION_KIND_LABELS).map(([kind, label]) => (
            <label key={kind} className="flex items-center gap-2"><input type="checkbox" checked={settings.kinds[kind] !== false} onChange={(e) => set({ kinds: { ...settings.kinds, [kind]: e.target.checked } })} /> {label}</label>
          ))}
        </fieldset>
        <div className="grid gap-3 md:grid-cols-3">
          <label><span className="font-medium">Quiet hours start</span><input type="time" className="mt-1 w-full rounded-lg border p-2" value={toTimeInput(settings.quiet_start)} onChange={(e) => set({ quiet_start: e.target.value || null })} /></label>
          <label><span className="font-medium">Quiet hours end</span><input type="time" className="mt-1 w-full rounded-lg border p-2" value={toTimeInput(settings.quiet_end)} onChange={(e) => set({ quiet_end: e.target.value || null })} /></label>
          <label><span className="font-medium">Time zone</span><input className="mt-1 w-full rounded-lg border p-2" value={settings.timezone} onChange={(e) => set({ timezone: e.target.value })} /></label>
        </div>
        <p className="text-muted-foreground">Push messages created during quiet hours wait until they end. In-app notifications are not delayed.</p>
        {error ? <p role="alert" className="font-medium text-red-600">{error}</p> : null}
        {message ? <p className="font-medium text-emerald-700">{message}</p> : null}
        <button type="submit" className="rounded-lg bg-primary px-4 py-2 font-semibold text-primary-foreground">Save notification settings</button>
      </form>
      <div className="mt-6 border-t pt-4 text-sm">
        <p className="font-medium">Push devices</p>
        {devices.length === 0 ? <p className="mt-1 text-muted-foreground">No phone is registered. Open Settings in the SkillRadar mobile app to register one.</p> : (
          <ul className="mt-2 space-y-2">
            {devices.map((d) => (
              <li key={d.id} className="flex items-center justify-between rounded-lg bg-muted px-3 py-2">
                <span>{d.platform} · ending {d.token_suffix} · last seen {new Date(d.last_seen_at).toLocaleDateString()}</span>
                <button type="button" onClick={() => void revoke(d)} className="font-semibold text-red-600">Remove</button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </Card>
  );
}

function ExtensionCard() {
  const [pairing, setPairing] = useState<ExtensionPairingCode | null>(null);
  const [left, setLeft] = useState(0);
  const [tokens, setTokens] = useState<ExtensionTokenRead[]>([]);
  const [error, setError] = useState<string | null>(null);

  const loadTokens = useCallback(() => {
    listExtensionTokens().then(setTokens, (err) => setError(errorMessage(err, "Could not load extension tokens.")));
  }, []);

  useEffect(loadTokens, [loadTokens]);

  // The code lives in component state only. When the countdown ends it is dropped.
  useEffect(() => {
    if (!pairing) return;
    const tick = () => {
      const remaining = secondsLeft(pairing.expires_at);
      setLeft(remaining);
      if (remaining === 0) setPairing(null);
    };
    tick();
    const timer = window.setInterval(tick, 1000);
    return () => window.clearInterval(timer);
  }, [pairing]);

  async function create() {
    setError(null);
    try {
      setPairing(await createExtensionPairingCode());
    } catch (err) {
      setError(errorMessage(err, "Could not create a pairing code."));
    }
  }

  async function revoke(token: ExtensionTokenRead) {
    setError(null);
    try {
      await revokeExtensionToken(token.id);
      loadTokens();
    } catch (err) {
      setError(errorMessage(err, "Could not revoke the token."));
    }
  }

  return (
    <Card>
      <CardTitle>Browser extension</CardTitle>
      <p className="mt-1 text-sm text-muted-foreground">The extension fills application forms from an approved pack. It never submits and never sees your sign-in. Load it unpacked (see docs/skillradar-agent.md), open its popup, and paste a pairing code.</p>
      <div className="mt-4 text-sm">
        {pairing ? (
          <div className="rounded-lg border border-primary/40 bg-muted p-4">
            <p className="font-medium">Pairing code (shown once)</p>
            <p className="mt-1 select-all font-mono text-2xl tracking-widest" data-testid="pairing-code">{pairing.code}</p>
            <p className="mt-1 text-muted-foreground">Expires in {formatCountdown(left)}. Paste it into the extension popup now.</p>
            <button type="button" onClick={() => setPairing(null)} className="mt-2 rounded-lg border px-3 py-1 font-semibold">Hide code</button>
          </div>
        ) : <button type="button" onClick={() => void create()} className="rounded-lg bg-primary px-4 py-2 font-semibold text-primary-foreground">Create pairing code</button>}
        {error ? <p role="alert" className="mt-2 font-medium text-red-600">{error}</p> : null}
      </div>
      <div className="mt-4 text-sm">
        <p className="font-medium">Paired extensions</p>
        {tokens.length === 0 ? <p className="mt-1 text-muted-foreground">None.</p> : (
          <ul className="mt-2 space-y-2">
            {tokens.map((t) => (
              <li key={t.id} className="flex items-center justify-between rounded-lg bg-muted px-3 py-2">
                <span>{t.name} · created {new Date(t.created_at).toLocaleDateString()} · {t.last_used_at ? `last used ${new Date(t.last_used_at).toLocaleDateString()}` : "never used"} · expires {new Date(t.expires_at).toLocaleDateString()}</span>
                <button type="button" onClick={() => void revoke(t)} className="font-semibold text-red-600">Revoke</button>
              </li>
            ))}
          </ul>
        )}
      </div>
    </Card>
  );
}

export function SettingsView() {
  return (
    <div className="space-y-6">
      <div>
        <Link href="/agent" className="text-sm font-semibold text-primary hover:underline">Back to the agent</Link>
        <h1 className="mt-2 text-3xl font-bold tracking-tight">Agent settings</h1>
      </div>
      <PreferencesCard />
      <NotificationsCard />
      <ExtensionCard />
    </div>
  );
}
