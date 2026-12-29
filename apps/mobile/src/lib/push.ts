import type { PushDeviceRead } from "@skillradar/shared";
import Constants from "expo-constants";
import * as SecureStore from "expo-secure-store";
import { Platform } from "react-native";

/**
 * Push registration. It never throws and it never loads expo-notifications unless an EAS project id is set,
 * so an app without push configured behaves exactly as before. The token is never logged.
 */
export type PushStatus = "not_configured" | "unsupported" | "denied" | "registered" | "error";

export type PushResult = { status: PushStatus };

export interface NotificationsModule {
  getPermissionsAsync(): Promise<{ status: string }>;
  requestPermissionsAsync(): Promise<{ status: string }>;
  getExpoPushTokenAsync(options: { projectId: string }): Promise<{ data: string }>;
  setNotificationChannelAsync?(id: string, channel: { name: string; importance: number }): Promise<unknown>;
}

export interface PushApi {
  registerPushDevice(payload: { expo_token: string; platform: "ios" | "android" }): Promise<PushDeviceRead>;
  deletePushDevice(id: number): Promise<void>;
}

export interface PushDeps {
  projectId: string | null;
  platform: string;
  isPhysicalDevice: () => boolean;
  loadNotifications: () => NotificationsModule;
  readDeviceId: () => Promise<string | null>;
  writeDeviceId: (value: string | null) => Promise<void>;
}

const DEVICE_ID_KEY = "skillradar.push_device_id";
// Android notification importance DEFAULT. Android 13 and later need a channel before the permission prompt.
const ANDROID_IMPORTANCE_DEFAULT = 3;

type Extra = { eas?: { projectId?: unknown } } | undefined;

/** Constants.expoConfig.extra.eas.projectId first, then EXPO_PUBLIC_EAS_PROJECT_ID. Blank means not configured. */
export function resolveProjectId(extra: Extra, env: Record<string, string | undefined> = { EXPO_PUBLIC_EAS_PROJECT_ID: process.env.EXPO_PUBLIC_EAS_PROJECT_ID }): string | null {
  const fromConfig = extra?.eas?.projectId;
  if (typeof fromConfig === "string" && fromConfig.trim()) return fromConfig.trim();
  const fromEnv = env.EXPO_PUBLIC_EAS_PROJECT_ID?.trim();
  return fromEnv ? fromEnv : null;
}

function defaultDeps(): PushDeps {
  return {
    projectId: resolveProjectId(Constants.expoConfig?.extra as Extra),
    platform: Platform.OS,
    isPhysicalDevice: () => {
      // Loaded lazily as well: expo-device is only needed once push is configured.
      // eslint-disable-next-line @typescript-eslint/no-require-imports
      return Boolean((require("expo-device") as { isDevice?: boolean }).isDevice);
    },
    // eslint-disable-next-line @typescript-eslint/no-require-imports
    loadNotifications: () => require("expo-notifications") as NotificationsModule,
    readDeviceId: () => SecureStore.getItemAsync(DEVICE_ID_KEY),
    writeDeviceId: (value) => (value === null ? SecureStore.deleteItemAsync(DEVICE_ID_KEY) : SecureStore.setItemAsync(DEVICE_ID_KEY, value)),
  };
}

export async function registerForPush(api: PushApi, deps: PushDeps = defaultDeps()): Promise<PushResult> {
  try {
    if (!deps.projectId) return { status: "not_configured" };
    if (deps.platform !== "ios" && deps.platform !== "android") return { status: "unsupported" };
    if (!deps.isPhysicalDevice()) return { status: "unsupported" };
    const notifications = deps.loadNotifications();
    if (deps.platform === "android" && notifications.setNotificationChannelAsync) {
      await notifications.setNotificationChannelAsync("default", { name: "Default", importance: ANDROID_IMPORTANCE_DEFAULT });
    }
    let permission = await notifications.getPermissionsAsync();
    if (permission.status !== "granted") permission = await notifications.requestPermissionsAsync();
    if (permission.status !== "granted") return { status: "denied" };
    const token = await notifications.getExpoPushTokenAsync({ projectId: deps.projectId });
    const device = await api.registerPushDevice({ expo_token: token.data, platform: deps.platform });
    await deps.writeDeviceId(String(device.id));
    return { status: "registered" };
  } catch {
    return { status: "error" };
  }
}

/** Removes this phone's push device on the server. Call before signing out. Never throws. */
export async function unregisterPush(api: PushApi, deps: Pick<PushDeps, "readDeviceId" | "writeDeviceId"> = defaultDeps()): Promise<void> {
  try {
    const stored = await deps.readDeviceId();
    const id = stored ? Number(stored) : NaN;
    if (Number.isInteger(id) && id > 0) await api.deletePushDevice(id);
  } catch {
    // The server drops the device later when Expo reports it as not registered.
  } finally {
    try {
      await deps.writeDeviceId(null);
    } catch {
      // Nothing more to do.
    }
  }
}

export const PUSH_STATUS_TEXT: Record<PushStatus, string> = {
  not_configured: "Push is not configured in this build (no EAS project id).",
  unsupported: "Push needs a physical iPhone or Android phone.",
  denied: "Notifications are turned off for SkillRadar in your phone settings.",
  registered: "Push is on for this phone.",
  error: "Could not register this phone for push. Try again later.",
};
