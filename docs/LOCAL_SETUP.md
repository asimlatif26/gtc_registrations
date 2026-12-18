# LOCAL_SETUP.md — Run and test on your own machine

Development is local only (DECISIONS I5). This gets the API, portal and gate app shell running against local
PostgreSQL, Redis, S3-compatible storage and an email catcher.

## 1. Install once
| Tool | Version | Check |
|---|---|---|
| Git | any recent | `git --version` |
| Docker Desktop (or Docker Engine + compose) | 24+ | `docker compose version` |
| uv (Python manager; installs Python 3.12 for you) | 0.5+ | `uv --version` |
| Node.js | 22 LTS | `node --version` |
| pnpm | 10 | `corepack enable && pnpm --version` |
| Expo Go app on an Android phone, or Android Studio emulator | optional | only for the gate app |

On Windows, use WSL2 (Ubuntu) for everything below.

## 2. Get the code
You receive `gtc.bundle` (a complete git repository in one file):
```bash
git clone gtc.bundle gtc
cd gtc
git log --oneline          # history is there; commit locally as you work
```
To take a newer bundle later: `git pull /path/to/new/gtc.bundle main`.

## 3. Start the local services
```bash
docker compose -f infra/docker-compose.yml up -d
docker compose -f infra/docker-compose.yml ps        # postgres, redis, s3, mail all "running"
```
| Service | Address | Notes |
|---|---|---|
| PostgreSQL 16 | localhost:5432 | user/pass/db `gtc`/`gtc`/`gtc`; test db `gtc_test` |
| Redis 7 | localhost:6379 | |
| S3 storage (SeaweedFS) | http://localhost:8333 | keys `gtc-local` / `gtc-local-secret` |
| Mailpit (email catcher) | http://localhost:8025 | every email the system sends lands here |

## 4. API
```bash
cd apps/api
cp ../../.env.example .env
uv sync
uv run python -m app.scripts.gen_signing_key --kid gtclocal --out-dir ../../keys   # your own local key
uv run alembic upgrade head
uv run python -m app.scripts.init_storage      # creates the two buckets
uv run python -m app.scripts.send_test_email   # then look at http://localhost:8025
uv run uvicorn app.main:app --reload
```
Check: http://localhost:8000/health → `{"status":"ok"}`, http://localhost:8000/public/keys → your `gtclocal` key,
http://localhost:8000/docs → API docs.

## 5. Web portal
```bash
cd apps/web
cp .env.example .env.local
pnpm install
pnpm dev
```
Open http://localhost:3000 and http://localhost:3000/verify (should list `gtclocal` while the API is running).

### Try institute onboarding (applications + admin approval)
With the API and portal running:
1. Make yourself an admin (asks for a password): `cd apps/api && uv run python -m app.scripts.create_admin --username admin@example.com --name "Local Admin"`
2. Optional: load a picker list, a CSV with `name,city,type` columns: `uv run python -m app.scripts.load_institute_catalog institutes.csv`
3. Apply as a focal person at http://localhost:3000/institute/apply. The 6-digit code arrives in Mailpit
   (http://localhost:8025). Use a made-up institute and CNIC, plus any PNG logo (600 px or more) and a photo.
4. Sign in at http://localhost:3000/admin/login, open the application under Institutes, pick a colour and approve.
5. In Mailpit, open the welcome email: it has the join link and a "set your password" link for the focal person.

`ENFORCE_APPLICATION_WINDOW=false` in `.env` lets the form work before applications open on 24 Dec.

### Try student registration and the focal dashboard
1. Load a demo institute (fake data, local only): `cd apps/api && uv run python -m app.scripts.seed_demo_institute --password 'pick-one' --seats 3`
   It prints the student link and the focal login.
2. Open the student link, register with any email (the code arrives in Mailpit), add a photo and a student ID card image
   (JPEG/PNG), submit. `/me` shows the status.
3. Sign in at http://localhost:3000/institute/login as the printed focal email, review the ID card and approve.

`ENFORCE_REGISTRATION_WINDOW=false` in `.env` lets students register before 27 Dec.

Daily digest to focal persons with students waiting (safe to re-run; sends once per Pakistan day):
`uv run python -m app.scripts.send_pending_digest`. On the server this becomes a 09:00 PKT cron job.

### Cards and printing
Card rendering needs Google Chrome or Chromium (autodetected; set `CHROME_PATH` otherwise). Load the event logos once:
`uv run python -m app.scripts.load_event_logos --dir /folder/with/cda.png,hec.svg,qau.png`. Then, signed in as a focal
person, open an approved student to see the card, or **Print cards** for A4/PVC/PNG files.

### Ports already taken?
Put overrides in `infra/.env` (git-ignored), e.g. `GTC_PG_PORT=5433`, then point `DATABASE_URL` / `TEST_DATABASE_URL`
in `apps/api/.env` and your shell at that port. For the API on another port: `uvicorn ... --port 8001` and
`NEXT_PUBLIC_API_URL=http://localhost:8001` in `apps/web/.env.local`.

## 6. Gate app shell (optional)
```bash
cd apps/scanner
pnpm install
pnpm start          # scan the QR with Expo Go, or press "a" for the emulator
```
The emulator reaches your laptop's API at 10.0.2.2:8000 (the default). On a real phone, set `expo.extra.apiUrl`
in `app.json` to your laptop's LAN address, e.g. `http://192.168.1.20:8000`, and run the API with
`uv run uvicorn app.main:app --host 0.0.0.0`.

## 7. Run all checks
```bash
./scripts/check.sh            # API lint + tests, web lint + typecheck + build, gate app typecheck + bundle
./scripts/check.sh api        # just one part
```
API tests need the docker services running (they use the `gtc_test` database and reset it each run).

## 8. Signing keys
- `keys/` is git-ignored. Each developer makes their own `gtclocal` key; never share it or put it in git.
- The production key `gtc27a` is generated **on the production API server only**, once hosting is chosen:
  `uv run python -m app.scripts.gen_signing_key --kid gtc27a --out-dir /etc/gtc/keys`, then `chmod 600`, then two
  encrypted offline backups held by two different organizers. Outside `local`, the API refuses to start without a key
  or with a key file readable by other users.
- `apps/api/tests/vectors/qr_vectors.json` uses a test key with a public seed (`gtctest`). It is for tests only.

## 9. Reset everything
```bash
docker compose -f infra/docker-compose.yml down -v   # deletes local database and storage
```
