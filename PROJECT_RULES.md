# PROJECT_RULES.md — Greening the Capital Conference: Registration & Verification System

Rules for anyone working in this repository. Read it fully, then `PLAN.md`, then the relevant spec.
Organizer answers live in `docs/DECISIONS.md` and override older text anywhere else.

## 1. What this project is

Attendee system for the **Greening the Capital Conference — Botanical Sciences and Allied Disciplines**
(19–21 January 2027, Gandhara Citizen Club, F-9 Park, Islamabad). Organizer: Prof. Dr. Mushtaq Ahmad, Dept. of Plant
Sciences, QAU. Partners: HEC, CDA. Poster: `docs/assets/event-poster.jpg`.

**The system is organised around institutes.** Each institute has one **focal person**, approved by the admin, who gets a
**seat quota** from the admin. Students register with their institute's **join code**; the focal person approves them
within the seats and **prints their institute's cards** from their dashboard. Only two categories exist: **Student** and **Focal Person**. Students register with an **institutional email** (domains listed by the
focal person; admin can switch the rule off per institute), a student ID card image and their enrollment number; only students use seats.
Cards carry the **institute's logo, colour and lost-and-found address**; only **printed** cards are valid (plus **paper entry slips**
bound at the help desk for walk-ins, lost and corrected cards), and focal persons must record hand-over. Government officials are out of scope. **Development is local only for now** (infrastructure pending).
One exhibition gate; assigned personnel scan cards with an offline-capable app; anyone can check a card on `/verify`.
Data is kept for future conferences.

| App | Users | Purpose |
|---|---|---|
| Public site (`apps/web`) | Everyone | Event info, `/institute/apply`, `/join/{code}`, `/verify` |
| Registrant pages (`/me`) | Registrants | Status, edit (no digital card — K3) |
| Institute dashboard (`/institute`) | Focal persons | Seats, approve students (ID card check), print cards, record hand-over |
| Admin console (`/admin`) | Organizers | Approve institutes, set seats, walk-ins, overrides, reports, exports |
| Gate backup (`/gate`) | Gate personnel without the APK | Same verification as the app; needs mobile data |
| Help desk (`/desk`) | Desk staff | Event-day lookup, walk-ins, lost cards (offline-capable PWA) |
| Gate app (`apps/scanner`) | Assigned gate personnel | Scan → verify → photo → log entry (offline-first, Android APK) |
| API (`apps/api`) | All | Single source of truth, seat enforcement, card rendering, QR signing |

## 2. Tech stack (proposed)
- API: Python 3.12, FastAPI, SQLAlchemy 2 + Alembic, PostgreSQL 16, Pydantic v2
- Jobs: RQ/arq + Redis (card rendering, print PDFs, Excel, email)
- Web: Next.js 16, TypeScript, Tailwind 4, React Hook Form + Zod
- Gate app: Expo SDK 58 (React Native), `expo-camera`, SQLite
- Cards: HTML/CSS templates → WeasyPrint (PDF), headless Chromium (PNG)
- Image work: Pillow + OpenCV (photo checks, logo processing, colour extraction in CIELAB)
- Excel: openpyxl · QR: Ed25519 (PyNaCl / `@noble/ed25519`) · Storage: S3-compatible (SeaweedFS locally; MinIO no longer ships community images) · Local email: Mailpit
- Auth: email OTP (registrants), password + OTP/TOTP (focal persons and staff) · Email only, no SMS

## 3. Repository layout
```
apps/
  api/app/
    models/       see docs/DATA_MODEL.md
    routers/      public, registrant, institute_apply, focal, admin, desk, verify, public_verify
    services/     cnic, photo, institute_logo, institute_colour, seats, qr, cards, print_layouts,
                  security_export, notify, audit, codes
    templates/    card_front.html, card_back.html, sheet_a4_9up.html, emails/
  web/            Next.js app (public, /me, /institute, /admin, /desk, /verify)
  scanner/        Expo gate app
docs/             specs (source of truth)
infra/            docker-compose, nginx, backups
```

## 4. Commands
Full walkthrough: `docs/LOCAL_SETUP.md`. Version control is **local git only** (no hosted remote).
```bash
docker compose -f infra/docker-compose.yml up -d            # postgres, redis, s3 (SeaweedFS), mail (Mailpit :8025)
cd apps/api && cp ../../.env.example .env && uv sync
uv run python -m app.scripts.gen_signing_key --kid gtclocal --out-dir ../../keys
uv run alembic upgrade head && uv run python -m app.scripts.init_storage
uv run uvicorn app.main:app --reload
uv run pytest -q
uv run python -m app.scripts.export_qr_vectors > tests/vectors/qr_vectors.json   # after changing QR format
cd apps/web && pnpm i && pnpm dev
cd apps/scanner && pnpm i && pnpm start
./scripts/check.sh                                          # everything CI runs
```
API code layout: settings `app/config.py` (`get_settings()`), DB `app/db.py` (`get_db()`, sync SQLAlchemy 2 + psycopg 3),
models `app/models/` (all imported in `app/models/__init__.py`; `Base`, `UUIDPkMixin`, `TimestampMixin` in `base.py`),
QR `app/services/qr.py` + `signing_keys.py` + `keyring.py`. Tests use real PostgreSQL (`TEST_DATABASE_URL`), schema
built by Alembic, each test in a rolled-back transaction (`db_session` fixture).

## 5. Non-negotiable rules
1. **CNIC / B-Form / passport numbers encrypted at rest**; student ID card images in an encrypted private bucket (AES-GCM, key from env) + keyed HMAC for duplicates and lookup. Never plaintext.
2. **Never log, print, or put in URLs**: ID numbers, phones, photos, OTPs, tokens. Use `mask_cnic()` (last 4 only) everywhere except the security Excel.
3. **Focal persons see only their own institute's registrations, with masked CNIC.** Every query in `routers/focal.py` is filtered by the focal person's institute in the service layer — never trust an institute id from the client.
4. **Seat limits are enforced in the database transaction** (`services/seats.py`, `SELECT … FOR UPDATE`), never only in the UI.
5. **One active focal person per institute** — enforced by a partial unique index.
6. **QR contains no personal data** (QR_SPEC.md). **Public verify page shows no name, photo or ID** (PUBLIC_VERIFY.md).
7. Private signing key never leaves the API server; clients get public keys only.
8. Full ID numbers leave the system only via the **security Excel**, super-admin only, audit-logged.
9. Every read/change of a person's record by staff or focal persons is audit-logged.
10. Photos and logos re-encoded server-side; served via short-lived signed URLs.
11. No real personal data in fixtures, tests, seeds, screenshots. Use fake institutes too.

## 6. Conventions
- Multi-event: reusable `person`, `institute`, `focal_person`; per-event `registration`, `event_institute`.
- Thin routers, logic in services, Pydantic models for every endpoint, Alembic for every schema change.
- Attendee codes: `GTC27-QAU-00041-K`. Slip serials: `S-0142` (QR tag `GTS1`).
- Platform split: **web portal for everyone; Android app only for gate personnel** (VERIFIER_APP.md §1).
- Store UTC, show Asia/Karachi.
- Issued cards keep a `theme_snapshot`; changing an institute profile never silently changes issued cards.
- Tests required for: seats (incl. concurrency), cnic, colour extraction, qr, print layout geometry (A4 positions, mirrored backs), exports.

## 7. Where to find things
| Topic | File |
|---|---|
| Organizer answers & assumptions | `docs/DECISIONS.md` |
| Plan, milestones, tasks | `PLAN.md` |
| Requirements and flows | `docs/REQUIREMENTS.md` |
| **Institutes, focal persons, seats, institute printing** | `docs/INSTITUTES_AND_FOCAL_PERSONS.md` |
| Architecture | `docs/ARCHITECTURE.md` |
| Schema | `docs/DATA_MODEL.md` |
| Endpoints | `docs/API.md` |
| QR token | `docs/QR_SPEC.md` |
| Card design and print layouts | `docs/CARD_DESIGN.md` |
| Gate app | `docs/VERIFIER_APP.md` |
| Event-day help desk | `docs/DESK_OPERATIONS.md` |
| Public verify page | `docs/PUBLIC_VERIFY.md` |
| Security, Excel export | `docs/SECURITY_PRIVACY.md` |
| Open questions | `docs/OPEN_QUESTIONS.md` |

## 8. Working on a task
1. Find it in `PLAN.md`, mark in progress. 2. Read the spec; spec wins over code unless you update the spec in the same PR.
3. Unclear and touching personal data, seats, security or the card face → add to `OPEN_QUESTIONS.md`, don't guess.
4. Tick it off with tests passing.
