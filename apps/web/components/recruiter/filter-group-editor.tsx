"use client";

import { emptyFilterGroup, type FilterGroupState, type FilterOperator, type MatchMode } from "@skillradar/shared";
import { ChipInput } from "./chip-input";

const MATCH_MODES: MatchMode[] = ["exact", "phrase", "prefix", "fuzzy"];

export function FilterGroupEditor({ label, group, onChange }: {
  label: string;
  group: Partial<FilterGroupState> | undefined;
  onChange: (next: FilterGroupState) => void;
}) {
  const current: FilterGroupState = { ...emptyFilterGroup(), ...group };
  const set = (patch: Partial<FilterGroupState>) => onChange({ ...current, ...patch });

  return (
    <fieldset className="space-y-2 rounded-lg border p-3">
      <legend className="px-1 text-sm font-semibold">{label}</legend>
      <ChipInput
        label={`${label} include`}
        tone="include"
        terms={current.include}
        onAdd={(term) => set({ include: [...current.include, term] })}
        onRemove={(term) => set({ include: current.include.filter((item) => item !== term) })}
      />
      <ChipInput
        label={`${label} exclude`}
        tone="exclude"
        terms={current.exclude}
        onAdd={(term) => set({ exclude: [...current.exclude, term] })}
        onRemove={(term) => set({ exclude: current.exclude.filter((item) => item !== term) })}
      />
      <div className="flex flex-wrap items-center gap-3 text-xs">
        <label className="flex items-center gap-1">
          Operator
          <select
            aria-label={`${label} operator`}
            className="rounded-md border px-1 py-0.5"
            value={current.operator}
            onChange={(event) => set({ operator: event.target.value as FilterOperator })}
          >
            <option value="or">OR</option>
            <option value="and">AND</option>
          </select>
        </label>
        <label className="flex items-center gap-1">
          Match
          <select
            aria-label={`${label} match mode`}
            className="rounded-md border px-1 py-0.5"
            value={current.match_mode}
            onChange={(event) => set({ match_mode: event.target.value as MatchMode })}
          >
            {MATCH_MODES.map((mode) => (
              <option key={mode} value={mode}>
                {mode}
              </option>
            ))}
          </select>
        </label>
      </div>
    </fieldset>
  );
}
