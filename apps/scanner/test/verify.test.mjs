// Node test: the app's TypeScript verifier must agree with the server on the shared vectors
// (apps/api/tests/vectors/qr_vectors.json) and the offline decision rules.
// Run: node --experimental-strip-types --test test/verify.test.mjs
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { createPublicKey, verify as nodeVerify } from "node:crypto";
import { verify, b64urlDecode, cborDecode } from "../src/qr.ts";
import { decide, eventDayIndex } from "../src/offline.ts";

const vectors = JSON.parse(readFileSync(new URL("../../api/tests/vectors/qr_vectors.json", import.meta.url)));
const ed25519 = (pub, msg, sig) => {
  const spki = Buffer.concat([Buffer.from("302a300506032b6570032100", "hex"), Buffer.from(pub)]);
  return nodeVerify(null, Buffer.from(msg), createPublicKey({ key: spki, format: "der", type: "spki" }), Buffer.from(sig));
};
const keys = new Map(vectors.keys.map((k) => [k.kid, b64urlDecode(k.public_key)]));

test("every shared vector gives the server's verdict", () => {
  assert.ok(vectors.cases.length >= 6);
  for (const c of vectors.cases) {
    const r = verify(c.token, keys, vectors.now, ed25519);
    assert.equal(r.verdict, c.expect, c.name);
  }
});

test("cbor decodes maps of text and ints", () => {
  // {"a": 1, "b": "x"} = a2 61 61 01 61 62 61 78
  assert.deepEqual(cborDecode(Uint8Array.from([0xa2, 0x61, 0x61, 0x01, 0x61, 0x62, 0x61, 0x78])), { a: 1, b: "x" });
  assert.throws(() => cborDecode(Uint8Array.from([0x61])));
});

test("event day index uses Pakistan time", () => {
  assert.equal(eventDayIndex("2027-01-19", new Date("2027-01-18T19:30:00Z")), 0); // 00:30 PKT on the 19th
  assert.equal(eventDayIndex("2027-01-19", new Date("2027-01-21T18:00:00Z")), 2);
  assert.equal(eventDayIndex("2027-01-19", new Date("2027-01-21T19:30:00Z")), null);
});

const person = { id: "p1", attendee_code: "GTC27-QAU-00041-K", card_version: 1, card_token_id: "t1", handed_over: false, days: 0b001 };
const look = (over = {}) => ({
  personByCode: (c) => (c === person.attendee_code ? person : undefined),
  personById: (id) => (id === "p1" ? person : undefined),
  slip: () => undefined,
  isSuperseded: () => false,
  entriesToday: () => 0,
  eventStart: "2027-01-19",
  ...over,
});
const card = (v = 1, d = 1) => ({ verdict: "ok", tag: "GTC1", payload: { t: "t1", c: person.attendee_code, v, d } });
const DAY1 = new Date("2027-01-19T06:00:00Z");

test("offline decisions match the server rules", () => {
  let d = decide(card(), look(), DAY1);
  assert.equal(d.colour, "green");
  assert.ok(d.notes.includes("Card not marked as handed over"));
  assert.equal(decide(card(), look({ entriesToday: () => 1 }), DAY1).suggested, "reentry");
  assert.equal(decide(card(), look(), new Date("2027-01-20T06:00:00Z")).result, "not_today");
  assert.equal(decide(card(), look({ isSuperseded: () => true }), DAY1).result, "replaced");
  assert.equal(decide(card(0), look(), DAY1).result, "replaced"); // older version than the roster
  assert.equal(decide(card(), look({ personByCode: () => undefined }), DAY1).checkOnline, true);
  assert.equal(decide({ verdict: "forged", tag: "GTC1" }, look(), DAY1).colour, "red");
  const slip = { verdict: "ok", tag: "GTS1", payload: { t: "s1" } };
  assert.equal(decide(slip, look(), DAY1).result, "slip_not_synced");
  const bound = { token_id: "s1", serial: "S-0001", status: "bound", registration_id: "p1", valid_days: 1 };
  assert.equal(decide(slip, look({ slip: () => bound }), DAY1).colour, "green");
  assert.equal(decide(slip, look({ slip: () => ({ ...bound, status: "voided" }) }), DAY1).result, "slip_voided");
});

test("the app's own Ed25519 library (@noble) gives the same verdicts", async () => {
  const ed = await import("@noble/ed25519");
  const { sha512 } = await import("@noble/hashes/sha2");
  ed.etc.sha512Sync = (...m) => sha512(ed.etc.concatBytes(...m));
  const noble = (pub, msg, sig) => ed.verify(sig, msg, pub);
  for (const c of vectors.cases) assert.equal(verify(c.token, keys, vectors.now, noble).verdict, c.expect, c.name);
});
