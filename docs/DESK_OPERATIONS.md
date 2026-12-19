# DESK_OPERATIONS.md — Event-day help desk and paper entry slips

The desk handles exceptions only (G6), runs on **mobile data** (E3) with an offline cache as backup, and has **no printer** (E2).
Walk-ins, lost cards and corrected cards get a **paper entry slip** — the one exception to hard-card-only (DECISIONS P1).

## 1. Cases
| Case | Action |
|---|---|
| Student registered but has no card | Look up → status, printed/handed-over, focal person's phone → call focal person |
| Card not marked handed over | Desk marks it after checking CNIC + photo (desk hand-over) |
| Card damaged but QR scans | Admit normally |
| **Card lost** | Admin **re-issues** the card (the lost version scans red) → desk issues a **slip** |
| **Wrong details on card** | Admin re-issues (focal can reprint later) → desk issues a **slip** for the event days |
| **Walk-in** (not registered) | Desk enters details + photo → **admin approves** (S5; seat rules apply) → desk issues a **slip** |
| Gate red/amber | Supervisor checks, overrides with reason |

## 2. Paper entry slips (no printer needed at the venue)

**Pre-printed blank slips.** Before the event, the admin generates a stock of blank slips (e.g. 300), each with its own
signed QR and serial number but **no person attached**. Organizers print them at their office (4 per A4 sheet, A6 size)
on **coloured paper** so they look clearly different from cards. At the desk, a blank slip is **bound** to an approved
registration by scanning it.

### Slip layout (A6, 105 × 148 mm)
```
┌──────────────────────────────┐
│ GREENING THE CAPITAL 2027    │
│ TEMPORARY ENTRY SLIP         │
│ Serial: S-0142               │
│        ┌──────────┐          │
│        │ QR CODE  │          │
│        └──────────┘          │
│ Name: ____________________   │  handwritten by desk
│ Institute: _______________   │
│ CNIC last 4: ____            │
│ Valid on: ☐19 ☐20 ☐21 Jan    │
│ Issued by: _______ (sign)    │
│ Not valid without CNIC.      │
└──────────────────────────────┘
```

### Issuing a slip
1. Registration exists and is approved (walk-in approved by admin, or existing student).
2. Desk takes the next blank slip and **scans its QR** in the desk console → chooses valid day(s) (default: today only) → **Bind**.
3. Desk writes name, institute and CNIC last 4 by hand, ticks the day, signs.
4. Slip handed over with the CNIC check; recorded as hand-over (`method = slip`).

Rules:
- One active slip per person; issuing a new one voids the previous slip.
- A slip never replaces a valid card that the person still has; for lost cards the card version is revoked first.
- Unused slips can be voided in bulk after the event. Lost blank slips are useless to others: an unbound slip scans **RED** at the gate.

### At the gate
The gate app treats a slip like a card: it verifies the slip QR's signature, looks up the binding, and shows the **bound
person's photo and full details**. Verdicts: GREEN (bound, valid today), RED (unbound, voided, wrong day).
If the gate phone hasn't synced since the slip was bound: AMBER "Slip not yet synced" → gate taps **Check online** (mobile data)
or a supervisor confirms with the desk.

## 3. Lookup
By CNIC/B-Form (HMAC match), attendee code, enrollment number + institute, name, or by scanning a card/slip QR.

## 4. Walk-ins
- Only **students** of an approved institute (and focal persons) — the only categories (P2).
- Desk: form + photo from the laptop/phone camera + CNIC/B-Form checked physically; student ID card photographed.
- Admin approves in the admin console (or on the desk device if the admin is at the desk). Seat limit applies; admin can raise the quota.
- Focal person is notified by email for their records.

## 5. Offline cache
Morning download (approved roster, thumbnails, lookup HMACs, statuses, slip stock list) in encrypted IndexedDB; queued actions
sync when mobile data returns. **Binding a slip and approving walk-ins need mobile data.** Wiped on logout and after 21 Jan.

## 6. Accounts
Role `desk` (OTP login, valid 19–21 Jan, masked IDs). Admin approval actions require an admin account. All actions audit-logged.
