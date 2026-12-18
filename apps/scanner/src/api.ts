// API client for the gate app. The session token lives in the Android Keystore (expo-secure-store).
import Constants from "expo-constants";
import * as SecureStore from "expo-secure-store";

export const DEFAULT_API: string = Constants.expoConfig?.extra?.apiUrl ?? "http://10.0.2.2:8000";
const TOKEN = "gtc.gate.token";
const API = "gtc.gate.api";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export const session = {
  token: () => SecureStore.getItemAsync(TOKEN),
  setToken: (t: string | null) => (t ? SecureStore.setItemAsync(TOKEN, t) : SecureStore.deleteItemAsync(TOKEN)),
  apiUrl: async () => (await SecureStore.getItemAsync(API)) ?? DEFAULT_API,
  setApiUrl: (u: string) => SecureStore.setItemAsync(API, u.replace(/\/+$/, "")),
};

export async function call<T>(path: string, init: { method?: string; body?: unknown; auth?: boolean; timeoutMs?: number } = {}): Promise<T> {
  const base = await session.apiUrl();
  const headers: Record<string, string> = {};
  if (init.body !== undefined) headers["Content-Type"] = "application/json";
  if (init.auth !== false) {
    const t = await session.token();
    if (t) headers.Authorization = `Bearer ${t}`;
  }
  const ctl = new AbortController();
  const timer = setTimeout(() => ctl.abort(), init.timeoutMs ?? 15000);
  try {
    const res = await fetch(`${base}${path}`, {
      method: init.method ?? (init.body === undefined ? "GET" : "POST"),
      headers,
      body: init.body === undefined ? undefined : JSON.stringify(init.body),
      signal: ctl.signal,
    });
    const data = await res.json().catch(() => null);
    if (!res.ok) throw new ApiError(res.status, data?.error?.message ?? `HTTP ${res.status}`);
    return data as T;
  } finally {
    clearTimeout(timer);
  }
}
