"use client";
import { useState } from "react";
import { checkSpelling, type SpellVariant, type SpellcheckResponse } from "@/lib/api";
import { errorMessage, primaryButtonClass } from "./shared";
const KIND_LABEL = { spelling: "Spelling", variant: "UK/US variant", grammar: "Grammar" } as const;
export function SpellingPanel({ variant }: { variant: SpellVariant }) {
  const [result, setResult] = useState<SpellcheckResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function run() {
    setLoading(true);
    setError(null);
    try {
      setResult(await checkSpelling(variant));
    } catch (err) {
      setError(errorMessage(err, "The spelling check failed."));
    } finally {
      setLoading(false);
    }
  }
  return (
    <div className="space-y-4">
      <p className="text-sm text-muted-foreground">Checks your latest resume for spelling, UK/US variants and common grammar slips. Proper nouns and technical terms are skipped. Change the variant above.</p>
      <button type="button" className={primaryButtonClass} disabled={loading} onClick={() => void run()}>{loading ? "Checking…" : `Check spelling and grammar (${variant})`}</button>
      {error ? <p className="text-sm font-medium text-red-600">{error}</p> : null}
      {result && result.issue_count === 0 ? <p className="text-sm font-medium text-green-700">No issues found.</p> : null}
      {result && result.issue_count > 0 ? (
        <ul className="space-y-2">
          {result.issues.map((issue, index) => (
            <li key={`${issue.offset}-${index}`} className="rounded-lg border p-3 text-sm">
              <span className="rounded-full bg-muted px-2 py-0.5 text-xs font-semibold">{KIND_LABEL[issue.kind]}</span>{" "}
              <span className="font-mono font-semibold">{issue.word}</span>
              <p className="mt-1 text-muted-foreground">{issue.message}</p>
              {(issue.suggestions ?? []).length > 0 ? <p className="mt-1">Suggestions: {(issue.suggestions ?? []).join(", ")}</p> : null}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
