// Offline store (VERIFIER_APP.md §6): SQLite in the app's private storage + an in-memory index for < 1 s lookups.
import * as SQLite from "expo-sqlite";
import type { Lookup, Person, SlipBinding } from "./offline";

let db: SQLite.SQLiteDatabase | null = null;
const people = new Map<string, Person>(); // by id
const byCode = new Map<string, Person>();
const slips = new Map<string, SlipBinding>();
const superseded = new Set<string>();
const todayEntries = new Map<string, number>(); // person id -> admits today on this phone
let eventStart = "2027-01-19";

export type QueuedEntry = {
  client_id: string;
  registration_id: string | null;
  card_version: number | null;
  credential: "card" | "slip";
  slip_id?: string | null;
  result: string;
  scanned_at: string;
  device_id: string;
  offline: boolean;
  override_reason?: string | null;
};

export async function open(): Promise<void> {
  if (db) return;
  db = await SQLite.openDatabaseAsync("gtc-gate.db");
  await db.execAsync(`
    PRAGMA journal_mode = WAL;
    CREATE TABLE IF NOT EXISTS meta (k TEXT PRIMARY KEY, v TEXT);
    CREATE TABLE IF NOT EXISTS people (id TEXT PRIMARY KEY, code TEXT, json TEXT);
    CREATE TABLE IF NOT EXISTS slips (token_id TEXT PRIMARY KEY, json TEXT);
    CREATE TABLE IF NOT EXISTS superseded (token_id TEXT PRIMARY KEY);
    CREATE TABLE IF NOT EXISTS thumbs (id TEXT PRIMARY KEY, b64 TEXT);
    CREATE TABLE IF NOT EXISTS entries (client_id TEXT PRIMARY KEY, json TEXT, synced INTEGER DEFAULT 0, person_id TEXT, day TEXT, result TEXT);
  `);
  await loadIndex();
}

const d = () => {
  if (!db) throw new Error("store not open");
  return db;
};

export const pktDay = (t = new Date()) => new Date(t.getTime() + 5 * 3600_000).toISOString().slice(0, 10);

async function loadIndex() {
  people.clear();
  byCode.clear();
  slips.clear();
  superseded.clear();
  todayEntries.clear();
  for (const r of await d().getAllAsync<{ json: string }>("SELECT json FROM people")) {
    const p = JSON.parse(r.json) as Person;
    people.set(p.id, p);
    byCode.set(p.attendee_code, p);
  }
  for (const r of await d().getAllAsync<{ json: string }>("SELECT json FROM slips")) {
    const s = JSON.parse(r.json) as SlipBinding;
    slips.set(s.token_id, s);
  }
  for (const r of await d().getAllAsync<{ token_id: string }>("SELECT token_id FROM superseded")) superseded.add(r.token_id);
  const today = pktDay();
  for (const r of await d().getAllAsync<{ person_id: string; n: number }>(
    "SELECT person_id, count(*) AS n FROM entries WHERE day = ? AND result IN ('admitted','reentry','manual_override') GROUP BY person_id",
    today,
  ))
    todayEntries.set(r.person_id, r.n);
  eventStart = (await getMeta("event_start")) ?? eventStart;
}

export const lookup: Lookup = {
  personByCode: (c) => byCode.get(c),
  personById: (id) => people.get(id),
  slip: (t) => slips.get(t),
  isSuperseded: (t) => superseded.has(t),
  entriesToday: (id) => todayEntries.get(id) ?? 0,
  get eventStart() {
    return eventStart;
  },
};

export async function getMeta(k: string): Promise<string | null> {
  const r = await d().getFirstAsync<{ v: string }>("SELECT v FROM meta WHERE k = ?", k);
  return r?.v ?? null;
}
export const setMeta = (k: string, v: string) => d().runAsync("INSERT OR REPLACE INTO meta (k, v) VALUES (?, ?)", k, v);

export type Roster = {
  generated_at: string;
  event: { code: string; starts_on: string; ends_on: string };
  people: Person[];
  removed: string[];
  slips: SlipBinding[];
  superseded_token_ids: string[];
};

export async function applyRoster(r: Roster, full: boolean): Promise<void> {
  await d().withTransactionAsync(async () => {
    if (full) await d().execAsync("DELETE FROM people; DELETE FROM slips; DELETE FROM superseded;");
    for (const p of r.people) await d().runAsync("INSERT OR REPLACE INTO people (id, code, json) VALUES (?, ?, ?)", p.id, p.attendee_code, JSON.stringify(p));
    for (const id of r.removed) {
      await d().runAsync("DELETE FROM people WHERE id = ?", id);
      await d().runAsync("DELETE FROM thumbs WHERE id = ?", id);
    }
    for (const s of r.slips) await d().runAsync("INSERT OR REPLACE INTO slips (token_id, json) VALUES (?, ?)", s.token_id, JSON.stringify(s));
    for (const t of r.superseded_token_ids) await d().runAsync("INSERT OR IGNORE INTO superseded (token_id) VALUES (?)", t);
    await setMeta("synced_at", r.generated_at);
    await setMeta("event_start", r.event.starts_on);
  });
  await loadIndex();
}

export async function missingThumbIds(): Promise<string[]> {
  const rows = await d().getAllAsync<{ id: string; json: string }>(
    "SELECT p.id, p.json FROM people p LEFT JOIN thumbs t ON t.id = p.id WHERE t.id IS NULL",
  );
  return rows.filter((r) => (JSON.parse(r.json) as Person).has_photo).map((r) => r.id);
}
export async function saveThumbs(items: { id: string; jpeg_b64: string }[]) {
  await d().withTransactionAsync(async () => {
    for (const t of items) await d().runAsync("INSERT OR REPLACE INTO thumbs (id, b64) VALUES (?, ?)", t.id, t.jpeg_b64);
  });
}
export async function thumb(id: string): Promise<string | null> {
  const r = await d().getFirstAsync<{ b64: string }>("SELECT b64 FROM thumbs WHERE id = ?", id);
  return r ? `data:image/jpeg;base64,${r.b64}` : null;
}

export async function queueEntry(e: QueuedEntry) {
  await d().runAsync(
    "INSERT INTO entries (client_id, json, person_id, day, result) VALUES (?, ?, ?, ?, ?)",
    e.client_id, JSON.stringify(e), e.registration_id, pktDay(new Date(e.scanned_at)), e.result,
  );
  if (e.registration_id && ["admitted", "reentry", "manual_override"].includes(e.result))
    todayEntries.set(e.registration_id, (todayEntries.get(e.registration_id) ?? 0) + 1);
}
export async function unsyncedEntries(): Promise<QueuedEntry[]> {
  return (await d().getAllAsync<{ json: string }>("SELECT json FROM entries WHERE synced = 0 LIMIT 500")).map((r) => JSON.parse(r.json));
}
export async function markSynced(ids: string[]) {
  for (const id of ids) await d().runAsync("UPDATE entries SET synced = 1 WHERE client_id = ?", id);
}
export async function counts() {
  const q = await d().getFirstAsync<{ n: number }>("SELECT count(*) AS n FROM entries WHERE synced = 0");
  return { people: people.size, queued: q?.n ?? 0, admittedToday: [...todayEntries.values()].reduce((a, b) => a + b, 0) };
}

/** Lost phone / sign-out / after the event: remove everything personal from the phone. */
export async function wipe() {
  await d().execAsync("DELETE FROM people; DELETE FROM slips; DELETE FROM superseded; DELETE FROM thumbs; DELETE FROM entries; DELETE FROM meta;");
  await loadIndex();
}
