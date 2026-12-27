import { registerForPush, resolveProjectId, unregisterPush, type NotificationsModule, type PushApi, type PushDeps } from "../push";

jest.mock("expo-constants", () => ({ __esModule: true, default: { expoConfig: { extra: {} } } }));
jest.mock("expo-secure-store", () => ({
  getItemAsync: jest.fn(async () => null),
  setItemAsync: jest.fn(async () => undefined),
  deleteItemAsync: jest.fn(async () => undefined),
}));

function fakeNotifications(permission: { initial: string; afterRequest: string }): jest.Mocked<NotificationsModule> {
  return {
    getPermissionsAsync: jest.fn(async () => ({ status: permission.initial })),
    requestPermissionsAsync: jest.fn(async () => ({ status: permission.afterRequest })),
    getExpoPushTokenAsync: jest.fn(async (_options: { projectId: string }) => ({ data: "ExponentPushToken[abcdefghij123456]" })),
    setNotificationChannelAsync: jest.fn(async () => undefined),
  };
}

function fakeApi(): jest.Mocked<PushApi> {
  return {
    registerPushDevice: jest.fn(async (_payload: { expo_token: string; platform: "ios" | "android" }) => ({ id: 7, platform: "ios", token_suffix: "3456]", created_at: "", last_seen_at: "" })),
    deletePushDevice: jest.fn(async (_id: number): Promise<void> => undefined),
  };
}

function deps(overrides: Partial<PushDeps> = {}): PushDeps & { stored: { value: string | null } } {
  const stored = { value: null as string | null };
  return {
    projectId: "project-123",
    platform: "ios",
    isPhysicalDevice: () => true,
    loadNotifications: () => {
      throw new Error("not expected");
    },
    readDeviceId: async () => stored.value,
    writeDeviceId: async (value) => {
      stored.value = value;
    },
    ...overrides,
    stored,
  };
}

describe("resolveProjectId", () => {
  it("prefers the Expo config, then the environment, and treats blanks as not configured", () => {
    expect(resolveProjectId({ eas: { projectId: "from-config" } }, { EXPO_PUBLIC_EAS_PROJECT_ID: "from-env" })).toBe("from-config");
    expect(resolveProjectId({}, { EXPO_PUBLIC_EAS_PROJECT_ID: " from-env " })).toBe("from-env");
    expect(resolveProjectId({ eas: { projectId: "  " } }, {})).toBeNull();
    expect(resolveProjectId(undefined, {})).toBeNull();
  });
});

describe("registerForPush", () => {
  it("returns not_configured without loading expo-notifications when there is no EAS project id", async () => {
    const load = jest.fn();
    const api = fakeApi();
    const result = await registerForPush(api, deps({ projectId: null, loadNotifications: load }));
    expect(result).toEqual({ status: "not_configured" });
    expect(load).not.toHaveBeenCalled();
    expect(api.registerPushDevice).not.toHaveBeenCalled();
  });

  it("returns denied when the permission is refused and registers nothing", async () => {
    const notifications = fakeNotifications({ initial: "undetermined", afterRequest: "denied" });
    const api = fakeApi();
    const result = await registerForPush(api, deps({ loadNotifications: () => notifications }));
    expect(result).toEqual({ status: "denied" });
    expect(notifications.requestPermissionsAsync).toHaveBeenCalledTimes(1);
    expect(notifications.getExpoPushTokenAsync).not.toHaveBeenCalled();
    expect(api.registerPushDevice).not.toHaveBeenCalled();
  });

  it("registers the token and remembers the device id when permission is granted", async () => {
    const notifications = fakeNotifications({ initial: "granted", afterRequest: "granted" });
    const api = fakeApi();
    const d = deps({ loadNotifications: () => notifications });
    const result = await registerForPush(api, d);
    expect(result).toEqual({ status: "registered" });
    expect(notifications.requestPermissionsAsync).not.toHaveBeenCalled();
    expect(notifications.getExpoPushTokenAsync).toHaveBeenCalledWith({ projectId: "project-123" });
    expect(api.registerPushDevice).toHaveBeenCalledWith({ expo_token: "ExponentPushToken[abcdefghij123456]", platform: "ios" });
    expect(d.stored.value).toBe("7");
  });

  it("creates the Android channel before asking for permission", async () => {
    const notifications = fakeNotifications({ initial: "granted", afterRequest: "granted" });
    const result = await registerForPush(fakeApi(), deps({ platform: "android", loadNotifications: () => notifications }));
    expect(result.status).toBe("registered");
    expect(notifications.setNotificationChannelAsync).toHaveBeenCalledWith("default", expect.objectContaining({ name: "Default" }));
  });

  it("reports unsupported on a simulator or the web without loading expo-notifications", async () => {
    const load = jest.fn();
    expect(await registerForPush(fakeApi(), deps({ isPhysicalDevice: () => false, loadNotifications: load }))).toEqual({ status: "unsupported" });
    expect(await registerForPush(fakeApi(), deps({ platform: "web", loadNotifications: load }))).toEqual({ status: "unsupported" });
    expect(load).not.toHaveBeenCalled();
  });

  it("never throws: a failing module or API call becomes an error status", async () => {
    const broken = fakeNotifications({ initial: "granted", afterRequest: "granted" });
    broken.getExpoPushTokenAsync.mockRejectedValue(new Error("network"));
    expect(await registerForPush(fakeApi(), deps({ loadNotifications: () => broken }))).toEqual({ status: "error" });
    const api = fakeApi();
    api.registerPushDevice.mockRejectedValue(new Error("409"));
    const ok = fakeNotifications({ initial: "granted", afterRequest: "granted" });
    expect(await registerForPush(api, deps({ loadNotifications: () => ok }))).toEqual({ status: "error" });
    expect(await registerForPush(fakeApi(), deps({ loadNotifications: () => { throw new Error("module missing"); } }))).toEqual({ status: "error" });
  });
});

describe("unregisterPush", () => {
  it("deletes the stored device on the server and clears it", async () => {
    const api = fakeApi();
    const d = deps();
    d.stored.value = "7";
    await unregisterPush(api, d);
    expect(api.deletePushDevice).toHaveBeenCalledWith(7);
    expect(d.stored.value).toBeNull();
  });

  it("does nothing when no device was registered", async () => {
    const api = fakeApi();
    await unregisterPush(api, deps());
    expect(api.deletePushDevice).not.toHaveBeenCalled();
  });

  it("still clears the stored id and does not throw when the server call fails", async () => {
    const api = fakeApi();
    api.deletePushDevice.mockRejectedValue(new Error("offline"));
    const d = deps();
    d.stored.value = "7";
    await expect(unregisterPush(api, d)).resolves.toBeUndefined();
    expect(d.stored.value).toBeNull();
  });
});
