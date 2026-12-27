export const STORAGE_KEY = "skillradar_extension";

export interface StoredAuth {
  token: string;
  expires_at: string;
}

/** The part of chrome.storage.local the extension uses. */
export interface StorageArea {
  get(keys: string): Promise<Record<string, unknown>>;
  set(items: Record<string, unknown>): Promise<void>;
  remove(keys: string): Promise<void>;
  setAccessLevel(options: { accessLevel: "TRUSTED_CONTEXTS" | "TRUSTED_AND_UNTRUSTED_CONTEXTS" }): Promise<void>;
}

/** Keeps the token readable by trusted extension contexts only, so content scripts cannot read it. */
export async function lockStorage(area: StorageArea): Promise<void> {
  await area.setAccessLevel({ accessLevel: "TRUSTED_CONTEXTS" });
}

export async function loadAuth(area: StorageArea): Promise<StoredAuth | null> {
  const stored = (await area.get(STORAGE_KEY))[STORAGE_KEY] as Partial<StoredAuth> | undefined;
  if (!stored || typeof stored.token !== "string" || !stored.token.startsWith("skx_")) return null;
  if (typeof stored.expires_at === "string" && Date.parse(stored.expires_at) <= Date.now()) return null;
  return { token: stored.token, expires_at: String(stored.expires_at ?? "") };
}

export async function saveAuth(area: StorageArea, auth: StoredAuth): Promise<void> {
  await lockStorage(area);
  await area.set({ [STORAGE_KEY]: auth });
}

export async function clearAuth(area: StorageArea): Promise<void> {
  await area.remove(STORAGE_KEY);
}
