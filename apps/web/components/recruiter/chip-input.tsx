"use client";

import { useState } from "react";

export function ChipInput({ label, terms, onAdd, onRemove, tone }: {
  label: string;
  terms: string[];
  onAdd: (term: string) => void;
  onRemove: (term: string) => void;
  tone: "include" | "exclude";
}) {
  const [draft, setDraft] = useState("");
  const chipClass = tone === "include" ? "bg-slate-100 text-slate-800" : "bg-red-50 text-red-700";

  function commit() {
    const value = draft.trim();
    if (value) onAdd(value);
    setDraft("");
  }

  return (
    <div className="space-y-1">
      <label className="text-xs font-medium text-muted-foreground">
        {label}
        <input
          className="mt-1 block w-full rounded-md border px-2 py-1 text-sm"
          value={draft}
          placeholder="Type and press Enter"
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter" || event.key === ",") {
              event.preventDefault();
              commit();
            }
          }}
          onBlur={commit}
        />
      </label>
      <div className="flex flex-wrap gap-1">
        {terms.map((term) => (
          <span key={term} className={`inline-flex items-center gap-1 rounded-full px-2 py-0.5 text-xs ${chipClass}`}>
            {term}
            <button type="button" aria-label={`Remove ${term} from ${label}`} className="font-bold" onClick={() => onRemove(term)}>
              ×
            </button>
          </span>
        ))}
      </div>
    </div>
  );
}
