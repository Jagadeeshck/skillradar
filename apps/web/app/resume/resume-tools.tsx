"use client";
import { useCallback, useEffect, useState } from "react";
import { ApiError, createResumeDocument, listResumeDocuments, type ResumeDocumentRead, type SpellVariant } from "@/lib/api";
import { AtsPanel } from "./ats-panel";
import { SpellingPanel } from "./spelling-panel";
import { SuggestionsPanel } from "./suggestions-panel";
import { VersionsPanel } from "./versions-panel";
import { errorMessage, primaryButtonClass, VariantToggle } from "./shared";
import { EmptyState } from "@/components/ui/empty-state";
import { Skeleton } from "@/components/ui/skeleton";
const TABS = [
  { id: "ats", label: "ATS check" },
  { id: "spelling", label: "Spelling and grammar" },
  { id: "suggestions", label: "Rewrite suggestions" },
  { id: "versions", label: "Versions and downloads" },
] as const;
type TabId = (typeof TABS)[number]["id"];
export function ResumeTools() {
  const [tab, setTab] = useState<TabId>("ats");
  const [variant, setVariant] = useState<SpellVariant>("en-GB");
  const [documents, setDocuments] = useState<ResumeDocumentRead[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const reload = useCallback(async () => {
    try {
      setDocuments(await listResumeDocuments());
    } catch (err) {
      setError(err instanceof ApiError && err.status === 404 ? null : errorMessage(err, "Could not load your CV versions."));
    } finally {
      setLoading(false);
    }
  }, []);
  useEffect(() => {
    listResumeDocuments().then(
      (rows) => {
        setDocuments(rows);
        setLoading(false);
      },
      (err) => {
        setError(err instanceof ApiError && err.status === 404 ? null : errorMessage(err, "Could not load your CV versions."));
        setLoading(false);
      },
    );
  }, []);
  async function createBase() {
    setBusy(true);
    setError(null);
    try {
      await createResumeDocument(variant);
      await reload();
    } catch (err) {
      setError(err instanceof ApiError && err.status === 404 ? "Upload a resume above first." : errorMessage(err, "Could not create your CV."));
    } finally {
      setBusy(false);
    }
  }
  const base = documents.find((doc) => doc.kind === "base");
  const needsBase = tab === "suggestions" || tab === "versions";
  return (
    <div className="space-y-5">
      <p className="text-sm text-muted-foreground">
        Your files are not stored. Suggestions never add facts, and you approve every change. The ATS score is our own estimate, not a real ATS result.
      </p>
      <div className="flex flex-wrap items-center gap-3">
        <VariantToggle value={variant} onChange={setVariant} />
      </div>
      <div role="tablist" className="flex flex-wrap gap-2 border-b pb-2">
        {TABS.map((item) => (
          <button key={item.id} type="button" role="tab" aria-selected={tab === item.id} onClick={() => setTab(item.id)} className={`rounded-full border px-3 py-1 text-sm font-medium ${tab === item.id ? "bg-primary text-primary-foreground" : "bg-card"}`}>
            {item.label}
          </button>
        ))}
      </div>
      {error ? <p className="text-sm font-medium text-danger">{error}</p> : null}
      {tab === "ats" ? <AtsPanel variant={variant} /> : null}
      {tab === "spelling" ? <SpellingPanel variant={variant} /> : null}
      {needsBase && loading ? <Skeleton className="h-24" /> : null}
      {needsBase && !loading && !base ? (
        <EmptyState
          title="You have no editable CV yet"
          description="Create one from your latest uploaded resume to review suggestions and download DOCX or PDF files."
          action={<button type="button" className={primaryButtonClass} disabled={busy} onClick={() => void createBase()}>{busy ? "Creating…" : "Create my CV"}</button>}
        />
      ) : null}
      {tab === "suggestions" && base ? <SuggestionsPanel key={base.id} document={base} onChanged={() => void reload()} /> : null}
      {tab === "versions" && base ? <VersionsPanel documents={documents} onChanged={() => void reload()} /> : null}
    </div>
  );
}
