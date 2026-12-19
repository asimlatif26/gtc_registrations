# API.md — Endpoint overview

Base `https://api.<domain>/v1`. JSON. Auth: registrant session (email OTP) or staff/focal bearer token. `/docs` has full detail.

## Public
| Method | Path | Purpose |
|---|---|---|
| GET | `/event` | Active event, deadlines, open/closed flags |
| GET | `/institutes/catalog?q=` | Pre-loaded institute names for the application form |
| GET | `/join/{code}` | Institute name, logo, colour for a join code (404 if invalid/closed) |
| POST | `/auth/otp/request` · `/auth/otp/verify` | Email OTP |
| GET | `/public/keys` | QR public keys |
| POST | `/public/verify` | `{token}` or `{code}` → validity only |
| GET | `/public/event-logos/{cda,hec,qau}.webp` | Partner logos for the website, 320 px, cached 1 day (official files live in storage, not git) |
| POST | `/auth/staff/login` | `{username, password}` → `{access_token, role}` (sign-in pages route by role) |

## Institute application
| Method | Path | Purpose |
|---|---|---|
| POST | `/institute-applications` | Create (institute + focal person details) |
| POST | `/institute-applications/{id}/logo` | Upload logo → processed preview + colour swatches |
| POST | `/institute-applications/{id}/photo` | Focal person photo |
| POST | `/institute-applications/{id}/submit` | Submit to admin |

## Registrant
| Method | Path | Purpose |
|---|---|---|
| GET/PATCH | `/me/profile` | Reusable profile |
| POST | `/me/registrations` | `{join_code, …form}` — students only; creates a draft |
| GET/PATCH | `/me/registrations/current` | Status / edit while allowed |
| POST | `/me/photo` | Upload + crop |
| POST | `/me/student-card` | Student ID card image (required for students) |
| POST | `/me/registrations/current/submit` · `/withdraw` | |
| POST | `/registrations/otp/request` · `/registrations/otp/verify` | Students: `{email, join_code}`; rejects emails outside the institute's domains (`EMAIL_DOMAIN_NOT_ALLOWED`); verify returns `registrant_token` (send as `X-Registrant-Token`) |
| GET | `/me/photo.jpg` · `/me/student-card.jpg` | Own uploads |

## Focal person (`/focal/*` — always scoped to own institute server-side)
| Method | Path | Purpose |
|---|---|---|
| GET | `/focal/overview` | Seats, counts, join code/link |
| POST | `/focal/join-code/rotate` | New join code |
| GET | `/focal/registrations?status=` | Pending / approved / waitlisted / rejected |
| GET | `/focal/registrations/{id}` | Detail (masked CNIC; audit-logged) |
| POST | `/focal/registrations/{id}/approve` | `409 NO_SEATS_LEFT` if full |
| POST | `/focal/registrations/bulk-approve` | `{ids}` → approves up to seats left, reports the rest |
| POST | `/focal/registrations/{id}/reject` · `/request-changes` · `/waitlist` · `/revoke` | |
| POST | `/focal/registrations/{id}/reissue-request` | Ask admin to re-issue |
| POST | `/focal/print-jobs` | `{layout, selection, ids?, sort}` → job |
| GET | `/focal/print-jobs` · `/{id}` | Status + file link |
| GET | `/focal/registrations/{id}/student-card` | View student ID card image (audit-logged) |
| GET | `/focal/registrations/{id}/photo.jpg?thumb=` | Photo (full size audit-logged) |
| POST | `/focal/handovers` | `{ids}` or `{token}` (scanned) — required step |
| GET | `/focal/handovers/pending` | Printed-not-handed-over and not-printed lists |
| POST | `/focal/handovers/{id}/undo` | Undo a mistaken tick |
| GET | `/focal/cards/status` · `/focal/registrations/{id}/card/{front,back}.png` | Counts; card previews |
| GET | `/focal/registrations/{id}/card/{front,back}.jpg` · `/focal/registrations/{id}/card.zip` | Card as 300 DPI JPEG (own institute, approved only; counts as printed; audit-logged) |
| GET/PATCH | `/focal/institute` | Profile: address, phone, email domains (logo/colour via organizers) |
| GET | `/focal/poster-qr.svg` | QR of the registration link for the A4 poster |
| GET/POST | `/focal/seat-requests` | `{extra, reason}`; one pending at a time |
| GET | `/focal/exports/students.xlsx` | Own students, **no CNIC** |

## Admin
| Method | Path | Purpose |
|---|---|---|
| GET | `/admin/institute-applications` | Queue |
| POST | `/admin/institute-applications/on-behalf` | `{email}` → application token for that focal person (no email code); then the normal `/institute-applications` endpoints. Audit-logged |
| POST | `/admin/institute-applications/{id}/approve` | `{seat_quota, colour_hex}` |
| POST | `/admin/institute-applications/{id}/reject` · `/request-changes` | |
| GET | `/admin/institutes` | All with quota/used/pending/waitlist/printed |
| PATCH | `/admin/institutes/{id}/seats` | `{seat_quota}` (≥ used) |
| PATCH | `/admin/institutes/{id}/colour` | |
| POST | `/admin/institutes/{id}/replace-focal` · `/suspend` | |
| GET/POST | `/admin/seat-requests?status=` · `/{id}/decide` | `{granted, note}`: 0 = decline, partial allowed; raises quota under the seat lock |
| GET | `/admin/registrations` | All non-draft registrations, sorted by name; `q`, `institute`, `status`, `offset`, `limit` (default 100, max 500) |
| POST | `/admin/registrations/{id}/approve` · `/reject` · `/reissue` · `/revoke` | Admin override on any route |
| GET | `/admin/registrations/{id}/card/{front,back}.jpg` · `/admin/registrations/{id}/card.zip` | Any institute's card as JPEG (approved only; counts as printed; audit-logged) |
| POST | `/admin/walk-ins/{id}/approve` | Approve a desk walk-in (S5) |
| POST | `/admin/print-jobs` | Any institute's cards, on request |
| POST | `/admin/slips/generate` | `{count}` → blank slip PDF (4 × A6 per A4) |
| POST | `/admin/slips/void` | Void slips (bulk or single) |
| PATCH | `/admin/institutes/{id}/email-rule` | Switch institutional-email requirement on/off |
| POST/GET | `/admin/exports/security` · `/admin/exports/security/{id}` | Super admin; makes the encrypted file and returns the password once; one download |
| GET | `/admin/reports/institutes.xlsx` | Seats, approved, printed, handed over, entered |
| GET | `/admin/reports/handover` | Approved / printed / handed over per institute |
| GET | `/admin/reissue-requests` | Focal persons' re-issue requests |
| GET | `/admin/slips` · `/admin/slips/pdf?first=&last=` | Slip stock; printable PDF |
| GET | `/admin/dashboard` · `/admin/audit` · `/admin/staff` | |

## Desk and gate
Desk (built): `GET /desk/lookup?q=` (CNIC via HMAC, code, enrollment, name, or scanned QR), `POST /desk/handovers/{id}`,
`POST /desk/slips/bind` `{slip_token | serial, registration_id, days, reason}`, `POST /desk/walk-ins` (+ `/photo`, `/student-card`),
`GET /desk/institutes`; admin: `GET /admin/walk-ins`, `POST /admin/walk-ins/{id}/approve`. Desk sees masked email/phone.
Gate: `GET /verify/slips?since=` (bindings), `POST /verify/slips/check` (online check).
Gate (built): `GET /verify/me`, `POST /verify/check` `{token}|{code}` (online verdict + full details + today's entries),
`POST /verify/entries` (batch, idempotent by `client_id`; `manual_override` needs a supervisor + reason),
`GET /verify/roster?since=` (approved people, removed ids, slip bindings, superseded token ids), `POST /verify/thumbs`,
`GET /verify/registrations/{id}/photo.jpg`, `GET /verify/registrations/{id}/student-card` (supervisor, audit-logged).
Web backup scanner `/gate` uses the same endpoints. Admin staff accounts: `GET/POST /admin/staff`, `POST /admin/staff/{id}/deactivate`.

## Errors
`{ "error": { "code": "...", "message": "...", "fields": {...} } }` — codes include `VALIDATION`, `DUPLICATE_ID`,
`INVALID_JOIN_CODE`, `INSTITUTE_HAS_FOCAL`, `NO_SEATS_LEFT`, `QUOTA_BELOW_USED`, `REGISTRATION_CLOSED`,
`APPROVAL_CLOSED`, `EMAIL_DOMAIN_NOT_ALLOWED`, `ALREADY_REGISTERED`, `LOCKED`, `DUPLICATE_ENROLLMENT`, `PHOTO_REJECTED`, `LOGO_REJECTED`, `NOT_EDITABLE`, `RATE_LIMITED`, `FORBIDDEN`, `NOT_FOUND`.
