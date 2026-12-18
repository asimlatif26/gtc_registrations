# VERIFIER_APP.md — Gate verification

Assigned personnel only (V3), **one gate** (V2). Only **printed cards** are accepted (K3) — plus **paper entry slips** issued at the help desk (P1, QR_SPEC.md §4a). Scanning the QR must show
**everything security needs** about the attendee (K4).

## 1. Platform: Android app (primary) + web `/gate` page (backup)

| | Android app (Expo, APK) | Web page `/gate` in the portal |
|---|---|---|
| Works with no internet | ✓ Full roster + photos cached on the phone | Limited — browsers may clear cached data; iPhones especially |
| Scan speed | Fast native camera, torch, continuous scanning | Good on modern Android Chrome; slower/less reliable on older phones |
| Photo cache for 5,000 people | Encrypted app storage | Browser storage quotas vary |
| Device control | Device registration, remote wipe, auto-wipe | Weaker |
| Install | APK sideloaded on assigned phones (no Play Store wait) | Just a link |
| iPhone support | No (APK) | ✓ |

**Decision:** gate personnel use the **Android app**. The **web `/gate` page** reuses the same verification code and is the
backup for an iPhone or a phone where the APK can't be installed — it needs mobile data.

**Everyone else uses the web portal:** admin, focal persons (dashboard, approvals, printing, hand-over), help desk, students,
and the public verify page. No app install needed for them.

## 2. Roles
| Role | Can do |
|---|---|
| `gate` | Scan, admit, see full attendee details |
| `admin` (supervisor) | + override, revoke |

## 3. What a scan shows (K4)
From the synced roster (works offline), never from the QR itself:
- **Large photo**
- Full name
- Institute name, logo and colour (matches card)
- Category (Student / Focal Person)
- Credential type: **Card** or **Paper slip** (with slip serial — staff check it matches the slip in hand)
- Department, programme, semester
- **Enrollment / registration number**
- CNIC / B-Form — **last 4 digits** (to check against the physical CNIC)
- Valid days
- Card version (current or replaced)
- Hand-over status
- Focal person name + phone (to call if there's a problem)
- Today's entry log
- Supervisor only: button to view the student ID card image (online only)

## 4. Screens
Login (password + TOTP, device registration, full download) → Scan → Result → Manual lookup (code) → History → Sync/Settings.

## 5. Verdicts (QR_SPEC.md §4)
- **GREEN:** genuine, current version, institute active, valid today. **Re-entry on the same day is also GREEN** (E4), shown as "Re-entry" in small text and logged.
- **GREEN + note:** card not marked as handed over in the focal dashboard → admit, entry logged, admin report flags the institute (T8; can be set to amber).
- **AMBER:** not registered for today (supervisor override); roster older than 30 min while online.
- **RED:** forged, unknown key, expired, revoked, replaced (old version), institute suspended, unknown code offline, slip unbound/voided/wrong day.
- **AMBER (slips):** slip genuine but binding not yet on this phone → **Check online** button.

## 6. Offline
SQLite roster (fields in §3 except student card image), institutes table, slip bindings, encrypted thumbnails (key in Android Keystore),
revocations, entry queue. Full sync each morning; delta sync every 2 min over mobile data when available.
Lost phone → admin revokes; data auto-wiped after 21 Jan.

## 7. Targets & hardware
< 1 s scan-to-verdict offline; full sync < 3 min on 4G. Gate: 2 active Android phones + 1 spare, power banks; printed list as last resort.

## 8. API
`POST /verify/login`, `GET /public/keys`, `GET /verify/roster?since=`, `GET /verify/institutes`, `GET /verify/thumbs?since=`,
`GET /verify/revocations?since=`, `POST /verify/entries`, `GET /verify/lookup?code=`, `POST /verify/override`,
`GET /verify/registrations/{id}/student-card` (supervisor, online, audit-logged).
