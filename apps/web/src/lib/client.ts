"use client";
// Browser-side API helper. Errors come back as { error: { code, message, fields } } (docs/API.md).
import { API_URL } from "@/lib/api";

export class ApiError extends Error {
  constructor(
    public status: number,
    public code: string,
    message: string,
    public fields: Record<string, string> = {},
  ) {
    super(message);
  }
}

type Auth = { admin?: boolean; application?: boolean };

const APP_TOKEN = "gtc.applicationToken";
const ADMIN_TOKEN = "gtc.adminToken";

// sessionStorage: cleared when the tab closes; tokens are never put in URLs (PROJECT_RULES.md rule 2).
export const tokens = {
  application: () => (typeof window === "undefined" ? null : sessionStorage.getItem(APP_TOKEN)),
  setApplication: (t: string | null) => (t ? sessionStorage.setItem(APP_TOKEN, t) : sessionStorage.removeItem(APP_TOKEN)),
  admin: () => (typeof window === "undefined" ? null : sessionStorage.getItem(ADMIN_TOKEN)),
  setAdmin: (t: string | null) => (t ? sessionStorage.setItem(ADMIN_TOKEN, t) : sessionStorage.removeItem(ADMIN_TOKEN)),
};

function headers(auth: Auth, json: boolean): HeadersInit {
  const h: Record<string, string> = {};
  if (json) h["Content-Type"] = "application/json";
  if (auth.admin && tokens.admin()) h["Authorization"] = `Bearer ${tokens.admin()}`;
  if (auth.application && tokens.application()) h["X-Application-Token"] = tokens.application()!;
  return h;
}

async function handle<T>(res: Response): Promise<T> {
  if (res.status === 204) return undefined as T;
  const body = await res.json().catch(() => null);
  if (!res.ok) {
    const e = body?.error;
    throw new ApiError(res.status, e?.code ?? "ERROR", e?.message ?? `Request failed (${res.status})`, e?.fields ?? {});
  }
  return body as T;
}

export async function api<T>(path: string, opts: { method?: string; body?: unknown; auth?: Auth } = {}): Promise<T> {
  const res = await fetch(`${API_URL}${path}`, {
    method: opts.method ?? (opts.body === undefined ? "GET" : "POST"),
    headers: headers(opts.auth ?? {}, opts.body !== undefined),
    body: opts.body === undefined ? undefined : JSON.stringify(opts.body),
  });
  return handle<T>(res);
}

export async function upload<T>(path: string, file: File, auth: Auth): Promise<T> {
  const fd = new FormData();
  fd.append("file", file);
  const res = await fetch(`${API_URL}${path}`, { method: "POST", headers: headers(auth, false), body: fd });
  return handle<T>(res);
}

/** Fetch an authenticated image and return an object URL for <img src>. */
export async function imageUrl(path: string, auth: Auth): Promise<string> {
  const res = await fetch(`${API_URL}${path}`, { headers: headers(auth, false) });
  if (!res.ok) throw new ApiError(res.status, "NOT_FOUND", "Image not available");
  return URL.createObjectURL(await res.blob());
}
