# PLAN.md — Build plan (v3: institutes + focal persons)

**Event:** 19–21 Jan 2027 · **Registration and focal approvals close:** 10 Jan · **Updated:** 18 Dec 2026 (round 3)

> **Development is local only for now** (DECISIONS I5). Milestones M1–M2 need a public server; every day the hosting/domain decision slips past ~22 Dec pushes them back. Local work continues regardless.

The system is now built around institutes (DECISIONS round 2). Order of work follows the order things happen:
institutes must be onboarded **before** students can register, so the institute application and admin approval ship first.
Printing moved to institutes, which removes the vendor dependency and gives everyone more time (cards can print the moment they're approved).

Legend: `[ ]` todo · `[~]` in progress · `[x]` done · (P1) must-have · (P2) nice-to-have

---

## Milestones

| # | Milestone | Target | Exit criteria |
|---|---|---|---|
| M0 | Decisions locked | 18 Dec ✅ / gaps G1–G6 + infra by 22 Dec | DECISIONS round 2 confirmed; domain, hosting, email chosen |
| M1 | **Institute applications open** | Wed 24 Dec | Focal persons can apply with logo/address; admin approves, sets seats, confirms colour; join codes issued |
| M2 | **Student registration opens** | Sat 27 Dec | Registration link + institutional email; ID card + enrollment no.; focal approval within seats; waitlist |
| M3 | Cards + institute printing | Fri 2 Jan | Institute-themed cards; A4 9-up duplex, PVC, PNG downloads from focal dashboard; alignment sheet tested on 2–3 real office printers |
| M4 | Gate app + public verify + help desk | Thu 8 Jan | APK on assigned phones, offline tested; `/verify` live; desk console ready |
| M5 | Registration closes | Sat 10 Jan 23:59 | |
| M6 | Security Excel | Sun 11 Jan | Final approved list exported (no photos) |
| M7 | Institutes print and hand out cards | 11–18 Jan | Hand-over recorded in dashboard; reminders 15 Jan; organizers chase institutes below 100% |
| M8 | Rehearsal | Sat 17 Jan | Mock gate with cards printed on 3 different institute printers; offline switch-over |
| M9 | Event | 19–21 Jan | Gate entries logged; help desk handles walk-ins and lost cards |

---

## Phase 0 — Foundations (18–22 Dec)
- [x] Round 1 + round 2 answers logged (`docs/DECISIONS.md`)
- [x] Assumptions G1–G6 confirmed (round 3)
- [x] (P1) Monorepo skeleton, docker-compose (Postgres, Redis, SeaweedFS S3, Mailpit for emails), CI (`scripts/check.sh`; GitHub workflow kept for later) — **local**
- [ ] (P1, blocked) Domain, hosting (Pakistan), email provider — organizers deciding
- [ ] (P1, blocked) Server, TLS, encrypted off-server backups
- [~] (P1) Ed25519 key `gtc27a`; offline backups of key — key tooling done (`gen_signing_key`, 0600, refuses overwrite, strict perms outside local); `gtc27a` itself is generated on the production server once hosting exists
- [ ] (P1) Pre-load institute list (HEC-recognised universities: name, city) for the application picker
- [ ] (P1) Event logos (CDA, HEC, QAU) in high resolution

## Phase 1 — Institute onboarding (20–24 Dec) → M1
API
- [ ] (P1) Models + migrations: `event`, `category`, `institute`, `event_institute`, `focal_person`, `seat_request`, `person`, `photo`, `staff_user`, `audit_log`, `otp`
- [x] (P1) `services/cnic.py` (CNIC + B-Form + passport): validate, encrypt, HMAC, mask — tests
- [~] (P1) `services/photo.py`: re-encode, EXIF strip, one-face/blur/brightness checks (re-encode + crop done for focal photos; face/blur/brightness checks to do)
- [x] (P1) `services/institute_logo.py`: accept PNG/SVG, trim, normalise to transparent 1000 px PNG
- [x] (P1) `services/institute_colour.py`: Lab k-means swatches, contrast fix, CIEDE2000 vs other institutes — tests with sample logos
- [x] (P1) Institute application endpoint (with email OTP); one-active-focal-per-institute check
- [x] (P1) Admin: list applications, approve (seat quota + colour), reject, request changes; join code generation; focal login creation; welcome email (focal person's own card waits for phase 3)
- [~] (P1) Audit log everywhere (append-only table; onboarding actions logged)
Web
- [x] (P1) "Register your institute" form with logo upload + live colour swatches
- [x] (P1) Admin: institute applications queue, approve dialog (quota, colour picker with ΔE warnings)

## Phase 2 — Registration + focal approval (22–27 Dec) → M2
- [~] (P1) `/join/{code}`; institutional-email domain check at OTP step (admin can switch off per institute); student form; deadline enforcement — API + web (`/join`, `/join/[code]`, `/me`) done; browser-tested end to end
- [x] (P1) Student ID card upload (JPEG/PNG only, DECISIONS Q2 → re-encoded + AES-GCM encrypted) + enrollment number (unique per institute)
- [x] (P1) Focal dashboard: Overview (seats, link, poster), Pending (with ID card viewer), Approved, Waitlist, Profile — API + web `/institute` (overview, link, Pending with ID card viewer, Approved, Waitlist, bulk approve) done; printable A4 poster with QR (`/institute/poster`) and Profile (`/institute/profile`) done
- [x] (P1) Seat-limited approval for **students only** (default 50) with row lock; bulk approve; waitlist auto-promotion (back to Pending, focal approves)
- [x] (P1) Seat requests (focal → admin): one pending at a time, grant all/part/none, granted seats promote the waitlist
- [x] (P1) Admin seat dashboard (all institutes: quota, used, pending, waitlist) — `/admin/seats`, quota edit inline
- [x] (P1) Emails: application decisions, student status changes, daily pending digest to focal persons (`app.scripts.send_pending_digest`, once per PKT day; cron on the server once hosting exists)
- [x] (P1) Concurrency test: two focal sessions approving the last seat at the same time → exactly one succeeds (`tests/test_seat_concurrency.py`, verified to fail without the lock)

## Phase 3 — Cards and printing (26 Dec – 2 Jan) → M3
- [x] (P1) `services/qr.py` per QR_SPEC.md — steps 1–4 in `qr.py`, steps 5–8 + slips in `services/verification.py` (tests for every QR_SPEC §7 case)
- [x] (P1) Themed card templates (institute colour, logo, short name, address) + `theme_snapshot` (frozen at issue; `services/cards.py`)
- [x] (P1) Card rendered on approval; available only in focal/admin dashboards (no digital card to students); QAU logo shown once — issued at first need (preview/print) after approval, PNGs cached per version
- [x] (P1) Print jobs: A4 9-up duplex (mirrored backs), fronts-only/backs-only, alignment test page, CR80 single, PNG ZIP (`/institute/print`)
- [x] (P1) Selection: new / all / selected / re-issued; job log; printed counts
- [x] (P1) QR decode check + overflow check on every rendered card (zxing-cpp read-back; name/programme fitting with 'set a shorter card name')
- [x] (P1) Re-issue + revoke flows (admin; focal can request) — `/admin/registrations`; re-issue resets hand-over and old QR stops matching
- [ ] (P1) Test prints on 2–3 different office printers; adjust duplex offsets setting if needed
- [x] (P1) **Hand-over** in focal dashboard (tick or scan QR) — required; admin hand-over report; reminder 15 Jan (`/institute/handover` with camera scan; `app.scripts.send_handover_reminder`)
- [x] (P1) Blank paper slip generator (signed `GTS1` QRs, serials, A6 × 4 per A4 PDF); organizers print stock by 16 Jan (`/admin/slips`)

## Phase 4 — Event-day tools (30 Dec – 8 Jan) → M4
- [~] (P1) Gate Android app (VERIFIER_APP.md): login, offline roster with full details + thumbnails, scan → verdict → entry, re-entry silent allow, sync, APK — app code done (offline verifier tested against the server's QR vectors); APK build needs the Android SDK or Expo EAS (not on this machine)
- [x] (P1) Web `/gate` backup scanner (shares verification code with `/verify`) — camera/code, photo + full details, admit/deny logged, supervisor override with reason; `/admin/staff` for gate/desk accounts
- [x] (P1) Public verify page (PUBLIC_VERIFY.md) — scan or code, steps 1–7, no personal data, 20/IP/hour (Redis); CAPTCHA after 5 still to do
- [x] (P1) Help desk console (DESK_OPERATIONS.md): lookup, desk hand-over, walk-in entry → admin approval, **slip binding by scan** (`/desk`, `/admin/walk-ins`; offline cache not built — desk runs online on mobile data, E3)
- [x] (P1) Gate app: slip verification + binding sync + "Check online"
- [x] (P1) Security Excel export (SECURITY_PRIVACY.md §4) — super admin, encrypted .xlsx, password shown once, one download (`/admin/exports`); focal students export without IDs

## Phase 5 — Close and prepare (10–18 Jan) → M5–M8
- [ ] (P1) Deadline reminder to focal persons 8 Jan; registration + approvals close 10 Jan 23:59
- [ ] (P1) Security Excel 11 Jan (no photos)
- [ ] (P1) Daily printed / handed-over report per institute 11–18 Jan; reminder 15 Jan
- [ ] (P1) Security review, load test, backup restore test
- [ ] (P1) Staff guide (English + Urdu) for gate and desk; focal person guide (how to print, cut, hand out)
- [ ] (P1) Rehearsal

## Phase 6 — Event (19–21 Jan) and after
- [ ] Morning sync of gate/desk devices; end-of-day attendance report by institute
- [ ] After: reports per institute (seats, approved, printed, entered); devices wiped; event staff accounts disabled; data kept (D2)

---

## Risks
| Risk | Mitigation |
|---|---|
| Institutes onboard late → students can't register | Open applications 24 Dec; admin approves within 24 h; organizers personally invite expected institutes |
| Focal persons slow to approve | Daily digest; dashboard shows pending per institute; admin can approve on their behalf |
| Seat over-allocation | ✅ DB row lock + last-seat concurrency test; unique attendee code as a second backstop |
| Poor print quality / misaligned duplex | Alignment test sheet; fronts/backs separate PDFs; badge-holder option on plain paper |
| Institute never prints cards | Daily printed/handed-over report; organizers follow up — no desk printer, so this must be solved before the event |
| Walk-ins / lost cards on site | Pre-printed paper slips bound at the desk (needs mobile data at the desk) |
| Students without institutional email | ✅ Any email accepted (DECISIONS Q1); non-institutional ones flagged in the focal queue |
| Join code shared outside the institute | Focal approval is the gate; rotate code; optional email-domain badge |
| Similar institute colours | Logo + large short name on every card; ΔE warnings at approval |
| Focal persons see student data | Masked CNIC, scoped to own institute, audit log |
| No internet at venue | Offline-first gate and desk |
| Staff/admin password guessing | ✅ 5 wrong passwords → 15 min lock (`services/auth.py`, tests `test_auth_hardening.py`); TOTP still to do. Side effect: someone can lock an admin out for 15 min, accepted |
| Username discovery via login timing | ✅ argon2 runs for unknown usernames too |
| Email OTP guessing (fresh code every minute) | ✅ max 10 codes per email per 24 h (≤ 50 guesses/day against 1,000,000 codes) |
| Join code / OTP / login hammered from one IP | Per-IP rate limits at nginx once hosting exists (`limit_req`); join codes are only 4 characters (~920k per institute), so focal approval remains the real gate |
