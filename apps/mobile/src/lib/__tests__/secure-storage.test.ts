import { createChunkedStorage, type KeyValueStore } from "../secure-storage";

function memoryStore() {
  const data = new Map<string, string>();
  const store: KeyValueStore = {
    getItemAsync: async (key) => data.get(key) ?? null,
    setItemAsync: async (key, value) => {
      data.set(key, value);
    },
    deleteItemAsync: async (key) => {
      data.delete(key);
    },
  };
  return { data, store };
}

describe("createChunkedStorage", () => {
  it("round-trips a value larger than one chunk and keeps every entry under 2048 bytes", async () => {
    const { data, store } = memoryStore();
    const storage = createChunkedStorage(store);
    const value = "x".repeat(5000);
    await storage.setItem("k", value);
    expect(await storage.getItem("k")).toBe(value);
    expect(data.get("k.count")).toBe("3");
    for (const stored of data.values()) expect(stored.length).toBeLessThan(2048);
  });

  it("removes old chunks when a shorter value replaces a longer one", async () => {
    const { data, store } = memoryStore();
    const storage = createChunkedStorage(store, 10);
    await storage.setItem("k", "a".repeat(35));
    await storage.setItem("k", "short");
    expect(await storage.getItem("k")).toBe("short");
    expect([...data.keys()].sort()).toEqual(["k.0", "k.count"]);
  });

  it("returns null for a missing key or a missing chunk and removes everything on removeItem", async () => {
    const { data, store } = memoryStore();
    const storage = createChunkedStorage(store, 4);
    expect(await storage.getItem("k")).toBeNull();
    await storage.setItem("k", "abcdefgh");
    data.delete("k.1");
    expect(await storage.getItem("k")).toBeNull();
    await storage.removeItem("k");
    expect(data.size).toBe(0);
  });
});
