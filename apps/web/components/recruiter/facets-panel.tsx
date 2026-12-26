"use client";

import { FILTER_FIELDS, type FilterField, type FilterMode } from "@skillradar/shared";
import type { FacetBucket } from "@/lib/api";
import { Card } from "@/components/ui/card";

export function FacetsPanel({ facets, onPick }: {
  facets: Record<string, FacetBucket[]> | undefined;
  onPick: (field: FilterField, key: string, mode: FilterMode) => void;
}) {
  const fields = FILTER_FIELDS.filter((field) => (facets?.[field] ?? []).length > 0);
  if (fields.length === 0) return null;
  return (
    <Card className="space-y-4 p-4">
      <h2 className="font-semibold">Facets</h2>
      <p className="text-xs text-muted-foreground">Click a value to include it. Use × (or shift-click) to exclude it.</p>
      {fields.map((field) => (
        <div key={field}>
          <h3 className="text-xs font-semibold uppercase text-muted-foreground">{field.replace(/_/g, " ")}</h3>
          <ul className="mt-1 space-y-1">
            {(facets?.[field] ?? []).slice(0, 8).map((bucket) => (
              <li key={bucket.key} className="flex items-center justify-between gap-1 text-sm">
                <button
                  type="button"
                  className="truncate text-left hover:underline"
                  onClick={(event) => onPick(field, bucket.key, event.shiftKey ? "exclude" : "include")}
                >
                  {bucket.key} <span className="text-muted-foreground">({bucket.count})</span>
                </button>
                <button
                  type="button"
                  aria-label={`Exclude ${bucket.key} from ${field}`}
                  className="px-1 text-red-600"
                  onClick={() => onPick(field, bucket.key, "exclude")}
                >
                  ×
                </button>
              </li>
            ))}
          </ul>
        </div>
      ))}
    </Card>
  );
}
