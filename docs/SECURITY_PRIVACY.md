# SECURITY_PRIVACY.md — Protecting attendee data

The database holds ID numbers, photos and phone numbers and ID card images of students (some under 18) and staff, is kept
**indefinitely** (D2), and is now accessed by **many focal persons at different institutes**. Each focal account is a
possible way in, so access is narrow by design.

## 1. Data and who sees it
| Data | Stored | Admin | Focal person (own institute only) | Desk / gate |
|---|---|---|---|---|
| CNIC / B-Form / passport no. | Encrypted + HMAC | Last 4 (full only in security export, super-admin) | Last 4 | Last 4 (supervisor) |
| Photo | Private bucket | ✓ | ✓ | ✓ thumbnail |
| Student ID card image | Private bucket, encrypted | ✓ | ✓ (to verify students) | Gate supervisor only, online, logged |
| Enrollment / registration no. | DB | ✓ | ✓ | ✓ |
| Phone, email | DB | ✓ | ✓ (needed to contact students) | Desk: masked |
| Name, programme, department, roll no. | DB | ✓ | ✓ | ✓ |
| Institute profile, logo, address | DB / bucket | ✓ | own | — |
| Entries, hand-over, print jobs | DB | ✓ | own institute | — |

## 2. Controls
- TLS/HSTS; private bucket; signed URLs ≤ 5 min.
- Field-level encryption of ID numbers; key separate from backups, backed up offline.
- Argon2id passwords; **focal persons and staff: password + OTP on new devices; TOTP strongly recommended for focal, required for admin/desk/gate**.
- **Tenant isolation:** every focal query filtered by the institute from the session, in the service layer; automated IDOR tests try to read/approve another institute's students.
- Seat operations in locked transactions (no race-condition over-approval).
- Rate limits + CAPTCHA on OTP, login, applications, registration, public verify; join-code lookups rate-limited to stop code guessing.
- Uploads (photos, student ID cards, logos) re-encoded (PDF ID cards rasterised to an image); SVG logos sanitised (strip scripts/external refs) or rasterised server-side.
- Audit log for every view/change/print/export; alert on unusual volume (e.g. a focal account exporting repeatedly).
- No personal data in logs, error tracker, analytics, URLs.
- Device caches encrypted, remote revoke, auto-wipe after the event.
- Encrypted off-server backups; restore tested.

## 3. Notice to registrants
No consent checkboxes (D1). Organizers accepted a one-line notice on every form (D4):
"Your details are shared with your institute's focal person and event security, and kept by the organizers for future conferences."

## 4. Security Excel export (V5)
Super-admin only; audit-logged; password-protected `.xlsx`, password sent separately. Delivered 11 Jan + updates for walk-ins.

Sheet `Attendees` — one row per approved registration:
S.No · Attendee Code · Full Name · CNIC/B-Form/Passport No. · Nationality · Gender · Category · Institute / Organization ·
Department · Programme / Designation · Enrollment / Registration No. · Contact Number · Email · City · Days Attending ·
Focal Person (name, phone) · Registration Source · Approved On.

Optional sheet `Institutes`: institute, focal person, phone, seats, approved count. **No photos** (D5).

Focal persons get their own **students export without ID numbers** (`/focal/exports/students.xlsx`).

## 5. Minors
Some first-year students may be under 18 (B-Form, accepted — G4). Same protections apply; their data is visible only to
their own focal person, admins, and gate staff (as listed above).

## 6. Legal context
PECA 2016 covers misuse of identity information; organizers should check HEC/QAU/CDA IT policies and current data
protection law given indefinite retention. Technical plan, not legal advice.

## 7. Threat model
| Threat | Mitigation |
|---|---|
| Forged cards (many printers, easy to copy designs) | Signed QR checked at gate; photo check; public verify |
| Compromised focal account | Scoped access, masked IDs, OTP/TOTP, audit + volume alerts, admin can suspend |
| Focal approves outsiders via leaked join code | Focal approval is the control; code rotation; email-domain badge |
| Seat over-allocation | DB locking + tests |
| Malicious logo upload (SVG scripts) | Sanitise/rasterise |
| Card used by someone else | Photo on card and in app; re-entry warning |
| Leak via security Excel | Password-protected, one-time delivery, logged |
| Stolen device | No full IDs on devices; encryption; revoke; wipe |
| Long-term exposure | Encryption, key separation, review focal/admin accounts before each new event |

## 8. Retention
Indefinite (D2). Event-only accounts (desk, gate) disabled after the event; focal accounts set to inactive until re-invited for
the next event; device caches wiped after 21 Jan.

## 9. Pre-launch checklist
- [ ] Admin/desk/gate TOTP; focal OTP flow tested
- [ ] Keys not in git; offline backups
- [ ] Backup restore tested
- [ ] IDOR tests across institutes pass
- [ ] Seat concurrency test passes
- [ ] SVG sanitisation test (malicious sample)
- [ ] Error tracker scrubbing verified
- [ ] Rate limits/CAPTCHA (OTP, join code, verify)
- [ ] Security Excel reviewed by organizers on test data
