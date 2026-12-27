"use client";
import { useEffect, useState } from "react";
import { checkAts, getResumeCompleteness, type AtsCheckResponse, type CompletenessResponse, type SpellVariant } from "@/lib/api";
import { buttonClass, errorMessage, primaryButtonClass, TargetPicker, type Target } from "./shared";
const BAND_LABEL = { good: "Good", needs_work: "Needs work", at_risk: "At risk" } as const;
const BAND_COLOUR = { good: "#15803d", needs_work: "#b45309", at_risk: "#b91c1c" } as const;
const STATUS_CLASS = { pass: "bg-green-100 text-green-800", warn: "bg-amber-100 text-amber-800", fail: "bg-red-100 text-red-800", not_assessed: "bg-muted text-muted-foreground" } as const;
function ScoreRing({ score, band }: { score: number; band: AtsCheckResponse["band"] }) {
  const radius = 52;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference * (1 - Math.max(0, Math.min(100, score)) / 100);
  return (
    <svg width="130" height="130" viewBox="0 0 130 130" role="img" aria-label={`Score ${score} out of 100, ${BAND_LABEL[band]}`}>
      <circle cx="65" cy="65" r={radius} fill="none" stroke="#e5e7eb" strokeWidth="12" />
      <circle cx="65" cy="65" r={radius} fill="none" stroke={BAND_COLOUR[band]} strokeWidth="12" strokeLinecap="round" strokeDasharray={circumference} strokeDashoffset={offset} transform="rotate(-90 65 65)" />
      <text x="65" y="72" textAnchor="middle" fontSize="30" fontWeight="700">{score}</text>
    </svg>
  );
}
export function AtsPanel({ variant }: { variant: SpellVariant }) {
  const [target, setTarget] = useState<Target>({});
  const [file, setFile] = useState<File | null>(null);
  const [report, setReport] = useState<AtsCheckResponse | null>(null);
  const [completeness, setCompleteness] = useState<CompletenessResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    getResumeCompleteness().then(setCompleteness, () => setCompleteness(null));
  }, []);
  async function run() {
    setLoading(true);
    setError(null);
    try {
      setReport(await checkAts(file, { ...target, variant }));
    } catch (err) {
      setError(errorMessage(err, "The ATS check failed."));
    } finally {
      setLoading(false);
    }
  }
  return (
    <div className="space-y-6">
      <div className="space-y-4 rounded-xl border p-4">
        <TargetPicker value={target} onChange={setTarget} />
        <label className="block text-sm">
          <span className="font-medium">Re-upload your file to check formatting (optional)</span>
          <input type="file" accept=".pdf,.docx,.txt" className="mt-1 block w-full max-w-md rounded-lg border bg-background p-2 text-sm" onChange={(event) => setFile(event.target.files?.[0] ?? null)} />
          <span className="mt-1 block text-xs text-muted-foreground">Without a file the file-level checks are not assessed.</span>
        </label>
        <button type="button" className={primaryButtonClass} disabled={loading} onClick={() => void run()}>{loading ? "Checking…" : "Run ATS check"}</button>
        {error ? <p className="text-sm font-medium text-red-600">{error}</p> : null}
      </div>
      {report ? (
        <section className="space-y-4">
          <div className="flex flex-wrap items-center gap-6">
            <ScoreRing score={report.score} band={report.band} />
            <div className="text-sm">
              <p className="text-lg font-semibold">{BAND_LABEL[report.band]}</p>
              {report.target ? <p className="text-muted-foreground">Target: {report.target.label} ({report.target.keyword_count} keywords)</p> : <p className="text-muted-foreground">No target chosen, so keyword coverage was not assessed.</p>}
              {report.score_basis.not_assessed.length > 0 ? <p className="text-muted-foreground">Not assessed: {report.score_basis.not_assessed.join(", ")}. The score is rescaled from the remaining checks.</p> : null}
              <p className="mt-2 max-w-xl text-xs text-muted-foreground">{report.disclaimer}</p>
            </div>
          </div>
          {report.keyword_warning ? <p className="text-sm text-amber-800">{report.keyword_warning}</p> : null}
          <ul className="space-y-2">
            {report.checks.map((check) => (
              <li key={check.id} className="rounded-lg border p-3 text-sm">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-medium">{check.label}</span>
                  <span className={`rounded-full px-2 py-0.5 text-xs font-semibold ${STATUS_CLASS[check.status]}`}>{check.status.replace("_", " ")}</span>
                </div>
                <p className="mt-1 text-muted-foreground">{check.message}</p>
                {(check.fixes ?? []).length > 0 ? <ul className="mt-1 list-disc pl-5">{(check.fixes ?? []).map((fix) => <li key={fix}>{fix}</li>)}</ul> : null}
              </li>
            ))}
          </ul>
          {report.target ? (
            <div className="grid gap-4 md:grid-cols-2">
              <div>
                <h4 className="text-sm font-semibold">Matched keywords</h4>
                <p className="mt-2 flex flex-wrap gap-2">{report.matched_keywords.length === 0 ? <span className="text-sm text-muted-foreground">None yet.</span> : report.matched_keywords.map((word) => <span key={word} className="rounded-full bg-green-100 px-2 py-0.5 text-xs">{word}</span>)}</p>
              </div>
              <div>
                <h4 className="text-sm font-semibold">Missing keywords</h4>
                <p className="mt-2 flex flex-wrap gap-2">{report.missing_keywords.length === 0 ? <span className="text-sm text-muted-foreground">None.</span> : report.missing_keywords.map((word) => <span key={word.name} className="rounded-full bg-red-100 px-2 py-0.5 text-xs">{word.name}</span>)}</p>
                <p className="mt-2 text-xs text-muted-foreground">Add a keyword only if it is true for you.</p>
              </div>
            </div>
          ) : null}
        </section>
      ) : null}
      <section className="rounded-xl border p-4">
        <div className="flex items-center justify-between">
          <h4 className="text-sm font-semibold">Profile completeness</h4>
          <button type="button" className={buttonClass} onClick={() => getResumeCompleteness().then(setCompleteness, (err) => setError(errorMessage(err, "Could not load completeness.")))}>Refresh</button>
        </div>
        {completeness ? (
          <div className="mt-3 space-y-2 text-sm">
            <p className="font-semibold">{completeness.percent}% complete</p>
            <ul className="space-y-1">
              {completeness.items.map((item) => (
                <li key={item.id}>{item.done ? "✓" : "○"} {item.label}{!item.done && item.hint ? <span className="text-muted-foreground"> · {item.hint}</span> : null}</li>
              ))}
            </ul>
          </div>
        ) : <p className="mt-2 text-sm text-muted-foreground">Upload a resume to see completeness.</p>}
      </section>
    </div>
  );
}
