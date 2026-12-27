/** Fields the extension never fills: diversity, equal opportunity, disability, veteran, criminal record, clearance, consent and similar. */
export const SENSITIVE_PHRASES = [
  "gender",
  "ethnicity",
  "ethnic",
  "race",
  "racial",
  "sexual orientation",
  "diversity",
  "religion",
  "pronouns",
  "equal opportunity",
  "eeo",
  "demographic",
  "disability",
  "disabled",
  "health condition",
  "veteran",
  "military service",
  "armed forces",
  "criminal",
  "convicted",
  "conviction",
  "background check",
  "security clearance",
  "clearance level",
  "date of birth",
  "marital status",
  "national insurance",
  "social security",
  "passport",
  "consent",
  "agree",
  "privacy",
  "terms and conditions",
  "terms of use",
  "gdpr",
  "data protection",
  "acknowledge",
  "i have read",
  "marketing",
  "talent community",
  "newsletter",
  "subscribe",
  "signature",
];

export function normalise(text: string): string {
  return text
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, " ")
    .trim();
}

/** Whole-phrase containment on normalised text, so "race" does not match "trace". */
export function containsPhrase(text: string, phrase: string): boolean {
  const haystack = ` ${normalise(text)} `;
  const needle = normalise(phrase);
  return needle.length > 0 && haystack.includes(` ${needle} `);
}

export function isSensitiveText(text: string): boolean {
  return SENSITIVE_PHRASES.some((phrase) => containsPhrase(text, phrase));
}

/** Input types the extension never writes to. */
export const NEVER_FILL_TYPES = new Set(["submit", "button", "image", "reset", "hidden", "password"]);
