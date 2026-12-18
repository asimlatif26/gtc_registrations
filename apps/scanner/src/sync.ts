// Sync (VERIFIER_APP.md §6): full download at sign-in/morning, delta every 2 minutes when online, thumbnails in
// batches, queued entries pushed. A 401 means the account was deactivated (lost phone): wipe the phone.
import { ApiError, call, session } from "./api";
import { b64urlDecode } from "./qr";
import * as store from "./store";

export type PublicKey = { kid: string; public_key: string };

export async function loadKeys(): Promise<Map<string, Uint8Array>> {
  const raw = await store.getMeta("keys");
  const list: PublicKey[] = raw ? JSON.parse(raw) : [];
  return new Map(list.map((k) => [k.kid, b64urlDecode(k.public_key)]));
}

export async function sync(full = false, onProgress?: (msg: string) => void): Promise<void> {
  try {
    onProgress?.("Keys…");
    const keys = await call<PublicKey[]>("/public/keys", { auth: false });
    await store.setMeta("keys", JSON.stringify(keys));
    const since = full ? null : await store.getMeta("synced_at");
    onProgress?.(full || !since ? "Downloading the attendee list…" : "Updating…");
    const roster = await call<store.Roster>(`/verify/roster${since ? `?since=${encodeURIComponent(since)}` : ""}`, { timeoutMs: 120_000 });
    await store.applyRoster(roster, full || !since);
    let missing = await store.missingThumbIds();
    while (missing.length) {
      onProgress?.(`Photos: ${missing.length} to go…`);
      const batch = missing.slice(0, 200);
      await store.saveThumbs(await call<{ id: string; jpeg_b64: string }[]>("/verify/thumbs", { body: { ids: batch }, timeoutMs: 60_000 }));
      missing = missing.slice(200);
    }
    await pushEntries();
    onProgress?.("");
  } catch (e) {
    if (e instanceof ApiError && e.status === 401) {
      await store.wipe();
      await session.setToken(null);
    }
    throw e;
  }
}

export async function pushEntries(): Promise<number> {
  const items = await store.unsyncedEntries();
  if (!items.length) return 0;
  await call("/verify/entries", { body: { entries: items } });
  await store.markSynced(items.map((i) => i.client_id));
  return items.length;
}
