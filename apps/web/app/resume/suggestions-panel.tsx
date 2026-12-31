"use client";
import { useEffect, useState } from "react";
import {
  acceptRewriteSuggestion,
  createRewriteSuggestions,
  listRewriteSuggestions,
  rejectRewriteSuggestion,
  type ResumeDocumentRead,
  type RewriteSuggestionRead,
} from "@/lib/api";
import { buttonClass, errorMessage, primaryButtonClass, TargetPicker, type Target } from "./shared";
type Part = { text: string; changed: boolean };
// Word-level diff (longest common subsequence). Returns the parts of `from` and of `to` that differ.
function diffWords(from: string, to: string): { before: Part[]; after: Part[] } {
  const a = from.split(/\s+/).filter(Boolean);
  const b = to.split(/\s+/).filter(Boolean);
  const table = Array.from({ length: a.length + 1 }, () => new Array<number>(b.length + 1).fill(0));
  for (let i = a.length - 1; i >= 0; i--) {
    for (let j = b.length - 1; j >= 0; j--) {
      table[i][j] = a[i] === b[j] ? table[i + 1][j + 1] + 1 : Math.max(table[i + 1][j], table[i][j + 1]);
    }
  }
  const before: Part[] = [];
  const after: Part[] = [];
  let i = 0;
  let j = 0;
  while (i < a.length && j < b.length) {
    if (a[i] === b[j]) {
      before.push({ text: a[i], changed: false });
      after.push({ text: b[j], changed: false });
      i++;
      j++;
    } else if (table[i + 1][j] >= table[i][j + 1]) {
      before.push({ text: a[i++], changed: true });
    } else {
      after.push({ text: b[j++], changed: true });
    }
  }
  while (i < a.length) before.push({ text: a[i++], changed: true });
  while (j < b.length) after.push({ text: b[j++], changed: true });
  return { before, after };
}
function Words({ parts, className }: { parts: Part[]; className: string }) {
  return <p className="mt-1 text-sm leading-6">{parts.map((part, index) => <span key={index} className={part.changed ? className : undefined}>{part.text} </span>)}</p>;
}
export function SuggestionsPanel({ document, onChanged }: { document: ResumeDocumentRead; onChanged: () => void }) {
  const [target, setTarget] = useState<Target>({});
  const [suggestions, setSuggestions] = useState<RewriteSuggestionRead[]>([]);
  const [tips, setTips] = useState<{ path: string; tip: string }[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  useEffect(() => {
    listRewriteSuggestions(document.id).then(
      (rows) => {
        setSuggestions(rows);
        setLoading(false);
      },
      (err) => {
        setError(errorMessage(err, "Could not load suggestions."));
        setLoading(false);
      },
    );
  }, [document.id]);
  async function generate() {
    setBusy(true);
    setError(null);
    try {
      const response = await createRewriteSuggestions(document.id, target);
      setTips(response.tips);
      setSuggestions(await listRewriteSuggestions(document.id));
    } catch (err) {
      setError(errorMessage(err, "Could not create suggestions."));
    } finally {
      setBusy(false);
    }
  }
  function replace(updated: RewriteSuggestionRead) {
    setSuggestions((current) => current.map((item) => (item.id === updated.id ? updated : item)));
  }
  async function decide(item: RewriteSuggestionRead, action: "accept" | "reject") {
    setBusy(true);
    setError(null);
    try {
      if (action === "accept") {
        const response = await acceptRewriteSuggestion(item.id);
        replace(response.suggestion);
        onChanged();
      } else {
        replace(await rejectRewriteSuggestion(item.id));
      }
    } catch (err) {
      setError(errorMessage(err, action === "accept" ? "Could not accept this suggestion. Regenerate the list and try again." : "Could not reject this suggestion."));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="space-y-4">
      <p className="text-sm text-muted-foreground">Suggestions rewrite your own wording only and never add facts. Nothing changes until you accept it.</p>
      <div className="space-y-3 rounded-xl border p-4">
        <TargetPicker value={target} onChange={setTarget} />
        <button type="button" className={primaryButtonClass} disabled={busy} onClick={() => void generate()}>{busy ? "Working…" : "Suggest improvements"}</button>
      </div>
      {error ? <p className="text-sm font-medium text-danger">{error}</p> : null}
      {loading ? <p className="text-sm text-muted-foreground">Loading…</p> : null}
      {!loading && suggestions.length === 0 ? <p className="text-sm text-muted-foreground">No suggestions yet. Choose Suggest improvements.</p> : null}
      <ul className="space-y-3">
        {suggestions.map((item) => {
          const diff = diffWords(item.before, item.after);
          return (
            <li key={item.id} className="rounded-xl border p-4">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                <span className="font-semibold capitalize">{item.section}</span>
                <span className="rounded-full bg-muted px-2 py-0.5 font-semibold">{item.status}</span>
              </div>
              <div className="mt-2 grid gap-3 md:grid-cols-2">
                <div>
                  <h4 className="text-xs font-semibold text-muted-foreground">Before</h4>
                  <Words parts={diff.before} className="rounded bg-danger/10 line-through" />
                </div>
                <div>
                  <h4 className="text-xs font-semibold text-muted-foreground">After</h4>
                  <Words parts={diff.after} className="rounded bg-success/10" />
                </div>
              </div>
              <p className="mt-2 text-sm text-muted-foreground">Reason: {item.reason}</p>
              {item.status === "blocked" ? (
                <p className="mt-2 text-sm font-medium text-danger">
                  Blocked: this wording adds something that is not in your CV ({(item.guardrail.violations ?? []).map((violation) => `${violation.kind}: ${violation.value}`).join("; ") || "unverified content"}). It cannot be accepted.
                </p>
              ) : null}
              {item.status === "pending" ? (
                <div className="mt-3 flex gap-2">
                  <button type="button" className={primaryButtonClass} disabled={busy} onClick={() => void decide(item, "accept")}>Accept</button>
                  <button type="button" className={buttonClass} disabled={busy} onClick={() => void decide(item, "reject")}>Reject</button>
                </div>
              ) : null}
            </li>
          );
        })}
      </ul>
      {tips.length > 0 ? (
        <section className="rounded-xl border p-4">
          <h4 className="text-sm font-semibold">Tips</h4>
          <ul className="mt-2 list-disc space-y-1 pl-5 text-sm">{tips.map((tip) => <li key={`${tip.path}-${tip.tip}`}>{tip.tip}</li>)}</ul>
        </section>
      ) : null}
    </div>
  );
}
