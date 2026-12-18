# QR_SPEC.md — QR token format and verification

## 1. Goals
Unforgeable (only the organizers' server signs), works offline, **no personal data** (DECISIONS C4), revocable, small.
Cards are printed on many different institute printers, so the QR must be robust: error correction **Q** and ≥ 25 mm.

## 2. Format
```
GTC1.<payload_b64url>.<signature_b64url>
```
Ed25519 signature over the ASCII bytes `GTC1.<payload_b64url>`. Payload is CBOR, base64url without padding.

| Key | Meaning | Example |
|---|---|---|
| `k` | key id | `"gtc27a"` |
| `t` | token id (random, 12 chars) | `"q3Zr8xP0aL2w"` |
| `c` | attendee code | `"GTC27-QAU-00041-K"` |
| `v` | card version | `1` |
| `g` | category | `"ST"` |
| `s` | institute short code | `"QAU"` |
| `d` | valid days bitmask | `7` |
| `i` | issued-at | unix s |
| `x` | expires-at | 22 Jan 2027 00:00 PKT |

No name, CNIC, phone, email. The institute short code isn't personal and lets an offline gate app with no roster still say
"genuine QAU student card, valid today".

≈ 200–230 chars → QR version 10–11 at level Q. Print ≥ 25 mm, 4-module quiet zone, black on white only.

## 3. Signing
```python
payload = cbor2.dumps({...})
head = b"GTC1." + b64url(payload)
token = head + b"." + b64url(signing_key.sign(head).signature)
```
Key from `QR_SIGNING_KEY_PATH`, never logged. `card.token_id` = `t`.

## 4. Verification order (gate app, desk)
1. Format `GTC1.` + 3 parts → else RED "Not a conference card"
2. Known `k` → else RED "Unknown issuer"
3. Signature valid → else RED "Forged / tampered"
4. Not expired → else RED "Expired"
5. `t` not revoked → else RED "Card revoked"
6. Roster version > `v` → RED "Replaced card — old version"
7. Institute suspended → RED "Institute not active" (rare; admin action)
8. Today not in `d` → AMBER "Not registered for today"
9. Else GREEN → photo large + full details from roster (K4) → staff compare → **Admit**.
   Same-day re-entry is GREEN with a small "Re-entry" label (E4). Card not marked handed over → GREEN with a note (T8).

Public verify page uses steps 1–7 only.

## 4a. Paper entry slips (P1)
Slip QR: `GTS1.<payload>.<signature>` — same Ed25519 key, different tag so a slip can never be mistaken for a card.
Payload: `k` key id, `t` slip token id, `n` serial (`S-0142`), `x` expiry. **No person in the QR** — the binding lives on the server and in the synced roster.
Gate checks: signature → slip not voided → bound to an approved registration → today in slip's valid days.
GREEN shows the bound person's photo and details. Unbound/voided/wrong day → RED. Signature valid but binding not yet synced on the phone → AMBER "Check online".

## 5. Keys
`gtc27a` (production), `gtcstg1` (staging), new key per future event. Public keys bundled + `GET /public/keys`.

## 6. Ordinary phones
See only a `GTC1.…` text string. The card back says "Verify: <domain>/verify".

## 7. Test vectors
API tests: valid, flipped payload byte, flipped signature byte, unknown key, expired, revoked, superseded, wrong day,
suspended institute. Exported as JSON for the gate app and web tests. Plus a **print robustness test**: render → print-simulate
(blur + JPEG + slight rotation) → decode, for every layout.
