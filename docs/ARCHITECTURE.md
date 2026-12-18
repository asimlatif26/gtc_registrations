# ARCHITECTURE.md — System design

## 1. Overview
```
 Focal persons ─┐
 Students ──────┤   ┌────────────────────────────────────────────┐
 Govt officials ┼──▶│ Web (Next.js)                              │◀── Help desk laptops (PWA, offline)
 Anyone ────────┤   │ public · /institute/apply · /join · /me ·  │
 Admins ────────┘   │ /institute · /admin · /desk · /verify      │
                    └─────────────────────┬──────────────────────┘
                                          │ HTTPS
                    ┌─────────────────────▼──────────────────────┐     ┌────────────┐
 Gate app (Android)▶│ API (FastAPI)                              │────▶│ PostgreSQL │
 (Expo, offline)    │ seats (row locks) · approvals · cards ·    │     └────────────┘
                    │ print jobs · exports · verify · QR signing │     ┌────────────┐
                    └─────────────────────┬──────────────────────┘────▶│ Object     │ photos, logos,
                                          │ enqueue                    │ store      │ cards, print PDFs
                    ┌─────────────────────▼──────────────────────┐     └────────────┘
                    │ Worker: logo processing + colour swatches, │────▶ Redis
                    │ photo checks, card render, A4/PVC print    │──▶ Email (SMTP, provider pending)
                    │ PDFs, Excel exports, emails/digests        │
                    └────────────────────────────────────────────┘
```

## 2. Services (API)
| Service | Responsibility |
|---|---|
| `institute_logo` | Validate PNG/SVG, sanitise SVG, trim whitespace, transparent 1000 px PNG + thumbnail |
| `institute_colour` | Lab k-means swatches, contrast adjustment, CIEDE2000 distance to other active institutes |
| `seats` | `approve_with_seat()` in a locked transaction; waitlist promotion; quota changes (≥ used) |
| `codes` | Join codes (`QAU-7K3P`, unambiguous alphabet), attendee codes with check char |
| `cards` | Render front/back from templates with `theme_snapshot`; QR via `qr` |
| `print_layouts` | A4 9-up geometry (mirrored backs for long-edge duplex), fronts/backs-only, alignment page, CR80 single, PNG ZIP |
| `security_export` | Password-protected Excel |
| `notify` | Emails, focal daily digest |
| `audit` | Append-only log |

## 3. Key sequences
**Institute onboarding:** apply (OTP) → logo → swatches → submit → admin approve (quota, colour) → focal login + join code + focal card → welcome email.

**Student approval:**
```
focal clicks Approve ─▶ BEGIN; lock event_institute row; count approved;
   if used < quota: status=approved, allocate code, enqueue render_card; COMMIT ─▶ email student
   else: ROLLBACK ─▶ 409 NO_SEATS_LEFT (UI offers Waitlist / Request seats)
```

**Printing:** focal chooses layout + selection → worker builds PDF from rendered card PNGs → link in dashboard → cards marked printed.

**Gate:** Android app (primary) or web `/gate` (backup, online). QR → local signature/revocation/version/institute checks → photo + verdict → Admit → entry queued/synced.

## 4. Deployment
**For now: local development only** (docker compose on the developer machine — DECISIONS I5). Production plan once infrastructure is chosen:
Single VPS in Pakistan (provider pending): 4 vCPU, 8 GB RAM, 160 GB SSD; docker compose + Nginx + Let's Encrypt.
Print PDF generation is the heaviest job (100 cards ≈ 200 PNGs composed) — run 2 workers.
Backups: nightly dump + 15-min WAL, encrypted, off-server; one copy outside the hosting provider (data kept indefinitely).

## 5. Environments
local (fake data, test key) · staging (`gtcstg1`, rehearsal, printer tests) · production (`gtc27a`).

## 6. Multi-event
New event = new `event` row + key; institutes/focal persons re-invited, seats set per event; people log in with the same email.
