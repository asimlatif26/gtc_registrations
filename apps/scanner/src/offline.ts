// Offline verdict from the synced roster: steps 5-8 of QR_SPEC.md §4 and slips (§4a), mirroring
// apps/api/app/services/verification.py so the phone and the server agree. Pure TypeScript.
import type { Result } from "./qr";

export type Colour = "green" | "amber" | "red";
export type Person = {
  id: string;
  attendee_code: string;
  full_name: string;
  card_name: string | null;
  category: "ST" | "FP";
  institute: { short_code: string; short_name: string; name: string; colour_hex: string | null };
  department: string | null;
  programme: string | null;
  semester: string | null;
  enrollment_no: string | null;
  id_type: string;
  id_masked: string;
  days: number;
  card_version: number | null;
  card_token_id: string | null;
  handed_over: boolean;
  focal_person: { name: string; phone: string | null };
  has_photo: boolean;
};
export type SlipBinding = { token_id: string; serial: string; status: string; registration_id: string | null; valid_days: number | null };

export type Lookup = {
  personByCode(code: string): Person | undefined;
  personById(id: string): Person | undefined;
  slip(tokenId: string): SlipBinding | undefined;
  isSuperseded(tokenId: string): boolean;
  entriesToday(personId: string): number; // admitted/re-entry entries logged today on this phone
  eventStart: string; // YYYY-MM-DD
};

export type Decision = {
  result: string;
  colour: Colour;
  message: string;
  credential: "card" | "slip" | null;
  person?: Person;
  slip?: SlipBinding;
  scannedVersion?: number;
  notes: string[];
  suggested: string; // gate_entry.result to log on Admit/Deny
  checkOnline?: boolean;
};

const RED = (result: string, message: string, suggested: string, extra: Partial<Decision> = {}): Decision => ({
  result, colour: "red", message, credential: null, notes: [], suggested, ...extra,
});

/** Event day index (0 = first day) in Pakistan time, or null outside the event. */
export function eventDayIndex(eventStart: string, now: Date): number | null {
  const pkt = new Date(now.getTime() + 5 * 3600_000).toISOString().slice(0, 10);
  const days = Math.round((Date.parse(pkt) - Date.parse(eventStart)) / 86_400_000);
  return days >= 0 && days <= 2 ? days : null;
}

function personChecks(p: Person, mask: number, base: Decision, look: Lookup, now: Date): Decision {
  const d = { ...base, person: p };
  const i = eventDayIndex(look.eventStart, now);
  if (i === null || !(mask & (1 << i))) {
    return { ...d, result: "not_today", colour: "amber", message: "Not registered for today", suggested: "denied_day" };
  }
  const notes: string[] = [];
  let suggested = "admitted";
  if (look.entriesToday(p.id) > 0) {
    notes.push("Re-entry");
    suggested = "reentry";
  }
  if (d.credential === "card" && !p.handed_over) notes.push("Card not marked as handed over");
  return { ...d, result: "valid", colour: "green", message: "Valid", notes, suggested };
}

export function decide(r: Result, look: Lookup, now: Date): Decision {
  if (r.verdict === "expired") return RED("expired", "Expired", "denied_invalid");
  if (r.verdict !== "ok" || !r.payload) {
    const msg = { not_ours: "Not a conference card", unknown_issuer: "Unknown issuer", forged: "Forged / tampered" }[
      r.verdict as "not_ours" | "unknown_issuer" | "forged"
    ];
    return RED("invalid", msg ?? "Not a valid conference card", "denied_invalid");
  }
  const p = r.payload;
  if (r.tag === "GTS1") {
    const s = look.slip(String(p.t));
    const base: Decision = { result: "", colour: "red", message: "", credential: "slip", slip: s, notes: [], suggested: "denied_slip" };
    if (!s) return { ...base, result: "slip_not_synced", colour: "amber", message: "Slip not yet synced", checkOnline: true };
    if (s.status === "voided") return { ...base, result: "slip_voided", message: "Slip voided" };
    const person = s.registration_id ? look.personById(s.registration_id) : undefined;
    if (s.status !== "bound" || !person) {
      return person ? { ...base, result: "slip_unbound", message: "Slip not issued to anyone" } : { ...base, result: "slip_not_synced", colour: "amber", message: "Slip not yet synced", checkOnline: true };
    }
    return personChecks(person, s.valid_days ?? 0, base, look, now);
  }
  const base: Decision = { result: "", colour: "red", message: "", credential: "card", scannedVersion: Number(p.v), notes: [], suggested: "denied_invalid" };
  if (look.isSuperseded(String(p.t))) return { ...base, result: "replaced", message: "Replaced card: old version", suggested: "denied_superseded", person: look.personByCode(String(p.c)) };
  const person = look.personByCode(String(p.c));
  if (!person) return { ...base, result: "unknown_offline", message: "Not on this phone's list (revoked or not synced)", suggested: "denied_revoked", checkOnline: true };
  if (person.card_version !== null && Number(p.v) < person.card_version) {
    return { ...base, result: "replaced", message: "Replaced card: old version", suggested: "denied_superseded", person };
  }
  return personChecks(person, Number(p.d), base, look, now);
}
