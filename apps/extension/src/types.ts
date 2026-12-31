export type FieldKind = "text" | "textarea" | "select" | "checkbox" | "radio" | "file";

export interface FieldMapping {
  key: string;
  kind: FieldKind;
  selectors: string[];
  autocomplete?: string[];
  labels: string[];
  names: string[];
  exclude?: string[];
  minScore?: number;
}

export interface AtsMapping {
  ats: string;
  version: 1;
  hosts: string[];
  fields: FieldMapping[];
}

/** What the content script needs from an approved pack. It never carries the extension token. */
export interface FillPack {
  profile: {
    first_name?: string | null;
    last_name?: string | null;
    full_name?: string | null;
    email?: string | null;
    phone?: string | null;
    city?: string | null;
    country?: string | null;
    links?: string[];
  };
  /** `suggested` answers are drafts: they are only filled once `approved` is true. */
  answers: { key: string; label: string; answer: string; suggested?: boolean; approved?: boolean }[];
  cover_letter: string;
  cv: { filename: string; mime: string; base64: string } | null;
}

export interface FillReport {
  ats: string;
  filled: { key: string }[];
  skipped: { key: string; reason: string }[];
  needs_input: { key: string; reason: string }[];
}
