export interface KeyValueStore {
  getItemAsync(key: string): Promise<string | null>;
  setItemAsync(key: string, value: string): Promise<void>;
  deleteItemAsync(key: string): Promise<void>;
}

/** expo-secure-store warns above 2048 bytes per value, so larger values are split. */
export const CHUNK_SIZE = 1800;

const countKey = (key: string) => `${key}.count`;
const chunkKey = (key: string, index: number) => `${key}.${index}`;

/** Async storage adapter for supabase-js that stores long values in several secure-store entries. */
export function createChunkedStorage(store: KeyValueStore, chunkSize: number = CHUNK_SIZE) {
  async function removeItem(key: string): Promise<void> {
    const count = Number((await store.getItemAsync(countKey(key))) ?? 0);
    for (let i = 0; i < count; i += 1) await store.deleteItemAsync(chunkKey(key, i));
    await store.deleteItemAsync(countKey(key));
  }

  return {
    async getItem(key: string): Promise<string | null> {
      const count = Number((await store.getItemAsync(countKey(key))) ?? 0);
      if (!count) return null;
      const parts: string[] = [];
      for (let i = 0; i < count; i += 1) {
        const part = await store.getItemAsync(chunkKey(key, i));
        if (part === null) return null;
        parts.push(part);
      }
      return parts.join("");
    },
    async setItem(key: string, value: string): Promise<void> {
      await removeItem(key);
      const chunks = value.match(new RegExp(`[\\s\\S]{1,${chunkSize}}`, "g")) ?? [];
      for (let i = 0; i < chunks.length; i += 1) await store.setItemAsync(chunkKey(key, i), chunks[i]);
      await store.setItemAsync(countKey(key), String(chunks.length));
    },
    removeItem,
  };
}
