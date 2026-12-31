"use client";

import { useState } from "react";
import type { SavedSearchRead } from "@/lib/api";
import { Card } from "@/components/ui/card";

export function SavedSearchesPanel({ items, error, onLoad, onSave, onDelete }: {
  items: SavedSearchRead[];
  error: string | null;
  onLoad: (item: SavedSearchRead) => void;
  onSave: (name: string) => Promise<void>;
  onDelete: (item: SavedSearchRead) => void;
}) {
  const [name, setName] = useState("");

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    const value = name.trim();
    if (!value) return;
    await onSave(value);
    setName("");
  }

  return (
    <Card className="space-y-3 p-4">
      <h2 className="font-semibold">Saved searches</h2>
      <form onSubmit={submit} className="flex gap-2">
        <input
          aria-label="Saved search name"
          className="min-w-0 flex-1 rounded-md border px-2 py-1 text-sm"
          maxLength={120}
          value={name}
          placeholder="Name this search"
          onChange={(event) => setName(event.target.value)}
        />
        <button type="submit" className="rounded-md bg-primary px-3 py-1 text-sm font-medium text-primary-foreground">
          Save current
        </button>
      </form>
      {error ? <p className="text-sm text-danger">{error}</p> : null}
      {items.length === 0 ? <p className="text-sm text-muted-foreground">No saved searches yet.</p> : null}
      <ul className="space-y-1">
        {items.map((item) => (
          <li key={item.id} className="flex items-center justify-between gap-2 text-sm">
            <button type="button" className="truncate text-left font-medium hover:underline" onClick={() => onLoad(item)}>
              {item.name}
            </button>
            <button type="button" aria-label={`Delete ${item.name}`} className="text-danger" onClick={() => onDelete(item)}>
              Delete
            </button>
          </li>
        ))}
      </ul>
    </Card>
  );
}
