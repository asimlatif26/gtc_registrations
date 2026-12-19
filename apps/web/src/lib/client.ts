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

export type Auth = { admin?: boolean; application?: boolean; applicationToken?: string; registrant?: boolean; focal?: boolean; gate?: boolean; desk?: boolean };

const APP_TOKEN = "gtc.applicationToken";
const ADMIN_TOKEN = "gtc.adminToken";
const REGISTRANT_TOKEN = "gtc.registrantToken";
const FOCAL_TOKEN = "gtc.focalToken";
const GATE_TOKEN = "gtc.gateToken";
const DESK_TOKEN = "gtc.deskToken";

function store(key: string) {
  return {
    get: () => (typeof window === "undefined" ? null : sessionStorage.getItem(key)),
    set: (t: string | null) => (t ? sessionStorage.setItem(key, t) : sessionStorage.removeItem(key)),
  };
}

// sessionStorage: cleared when the tab closes; tokens are never put in URLs (PROJECT_RULES.md rule 2).
export const tokens = {
  application: () => (typeof window === "undefined" ? null : sessionStorage.getItem(APP_TOKEN)),
  setApplication: (t: string | null) => (t ? sessionStorage.setItem(APP_TOKEN, t) : sessionStorage.removeItem(APP_TOKEN)),
  admin: () => (typeof window === "undefined" ? null : sessionStorage.getItem(ADMIN_TOKEN)),
  setAdmin: (t: string | null) => (t ? sessionStorage.setItem(ADMIN_TOKEN, t) : sessionStorage.removeItem(ADMIN_TOKEN)),
  registrant: store(REGISTRANT_TOKEN).get,
  setRegistrant: store(REGISTRANT_TOKEN).set,
  focal: store(FOCAL_TOKEN).get,
  setFocal: store(FOCAL_TOKEN).set,
  gate: store(GATE_TOKEN).get,
  setGate: store(GATE_TOKEN).set,
  desk: store(DESK_TOKEN).get,
  setDesk: store(DESK_TOKEN).set,
};

function headers(auth: Auth, json: boolean): HeadersInit {
  const h: Record<string, string> = {};
  if (json) h["Content-Type"] = "application/json";
  if (auth.admin && tokens.admin()) h["Authorization"] = `Bearer ${tokens.admin()}`;
  if (auth.application && tokens.application()) h["X-Application-Token"] = tokens.application()!;
  if (auth.applicationToken) h["X-Application-Token"] = auth.applicationToken; // organizers entering on someone's behalf
  if (auth.registrant && tokens.registrant()) h["X-Registrant-Token"] = tokens.registrant()!;
  if (auth.focal && tokens.focal()) h["Authorization"] = `Bearer ${tokens.focal()}`;
  if (auth.gate && tokens.gate()) h["Authorization"] = `Bearer ${tokens.gate()}`;
  if (auth.desk && tokens.desk()) h["Authorization"] = `Bearer ${tokens.desk()}`;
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

/** Download an authenticated file (print jobs): fetch as blob, then save via a temporary link. */
export async function download(path: string, auth: Auth, fallbackName: string): Promise<void> {
  const res = await fetch(`${API_URL}${path}`, { headers: headers(auth, false) });
  if (!res.ok) throw new ApiError(res.status, "NOT_FOUND", "The file is not available.");
  const name = /filename="([^"]+)"/.exec(res.headers.get("content-disposition") ?? "")?.[1] ?? fallbackName;
  const url = URL.createObjectURL(await res.blob());
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}
