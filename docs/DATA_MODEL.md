# DATA_MODEL.md — Database schema

PostgreSQL 16. All tables have `id UUID PK`, `created_at`, `updated_at` (UTC) unless noted.

Multi-event: `person`, `institute` and focal persons are reusable; per-event data lives on `registration` and `event_institute`.

## Reference

### `event`
code (`GTC27`), name, venue, starts_on, ends_on, institute_applications_open_at, registration_opens_at,
registration_closes_at (10 Jan 23:59 PKT), focal_approval_closes_at (10 Jan 23:59 PKT — S3), onsite_registration bool,
signing_kid (`gtc27a`), handover_gate_check (`note` | `amber`, default note), is_active.

### `category`
code (**FP, ST only** — P2/P3), name, uses_seat bool (true only for ST), requires_student_card bool (ST), default_days int2.

## Institutes

### `institute` (reusable)
| Column | Type | Notes |
|---|---|---|
| name | text unique | |
| short_name | varchar(12) | printed large on card |
| short_code | varchar(6) unique | used in attendee codes (`QAU`) |
| type | enum | university, college, research_institute, other (S4) |
| city | text | |
| hec_recognised | bool | pre-loaded list |
| lost_found_address | text | ≤ 3 lines, printed on card back |
| lost_found_phone | text | |
| logo_key | text | processed PNG (transparent, 1000 px) |
| logo_vector_key | text null | SVG if provided |
| colour_hex | varchar(7) | confirmed card colour |
| colour_suggestions | jsonb | swatches from logo analysis + ΔE warnings |
| colour_confirmed_by, colour_confirmed_at | | admin |
| email_domains | text[] | e.g. {qau.edu.pk, stu.qau.edu.pk} |
| require_institutional_email | bool | default true (S6); admin may switch off for an institute without student emails |
| status | enum | pending, active, suspended |

### `event_institute` (an institute's participation in one event)
| Column | Type | Notes |
|---|---|---|
| event_id, institute_id | FK | unique pair |
| focal_person_id | FK focal_person | **unique per row → one focal person per institute** |
| status | enum | applied, changes_requested, approved, rejected, suspended |
| seat_quota | int | default **50** (S1); set by admin; ≥ seats used |
| seats_requested | int | from application |
| join_code | varchar(12) unique | `QAU-7K3P`; regenerable |
| join_code_rotated_at | timestamptz | |
| approved_by, approved_at, review_note | | |

Seats used is computed: `count(registration where event_institute_id = X and status = 'approved' and category.uses_seat)`.
Approval runs in a transaction: `SELECT … FROM event_institute WHERE id = X FOR UPDATE`, count, compare, update.

### `focal_person`
person_id (FK person), institute_id, designation, department, official_email, staff_user_id (login), active, replaced_by (FK null).
Partial unique index: one **active** focal person per institute.

### `seat_request`
event_institute_id, requested_extra int, reason, status (pending, approved, partially_approved, rejected), granted int, decided_by, decided_at.

## People and registrations

### `person` (reusable)
title, full_name, card_name, gender, nationality, id_type (cnic, bform, passport), id_number_enc (AES-256-GCM),
id_number_hmac (unique), id_last4, passport_country, email (citext unique), phone_e164, city, current_photo_id.

### `registration` (one per person per event)
| Column | Type | Notes |
|---|---|---|
| event_id, person_id | FK | unique pair |
| category_id | FK | |
| event_institute_id | FK | always set (every attendee belongs to an institute) |
| enrollment_no | text null | required for ST (G4); unique per institute per event |
| student_card_doc_id | FK document null | required for ST |
| department, designation | text null | |
| extra | jsonb | programme, semester, roll number, office city… |
| days | int2 | |
| photo_id | FK photo | |
| status | enum | draft, submitted, waitlisted, changes_requested, approved, rejected, revoked, withdrawn |
| approval_route | enum | focal, admin (walk-ins and overrides) |
| reviewed_by (FK staff_user), reviewed_at, review_note | | |
| attendee_code | varchar(20) unique null | `GTC27-QAU-00041-K` |
| card_version | int | |
| institutional_email_verified | bool | email domain matched institute |
| handed_over_at, handed_over_by, handed_over_method | null | **required step** (G5): `focal_tick`, `focal_scan`, `desk`, `slip` |
| source | enum | online, onsite, admin |

### `document`
registration_id, kind (`student_card`), object_key (private, encrypted bucket), sha256, mime, size_bytes, uploaded_at.
Viewable by the institute's focal person, admins, and gate supervisors (online, audit-logged).

### `photo`
person_id, original_key, processed_key (600×750), thumb_key (200×250), face_count, blur_score, brightness, status, taken_via.

### `card`
registration_id, version, token_id (unique), kid, issued_at, theme_snapshot jsonb (institute colour, logo key, address used —
so a later profile change doesn't silently alter an issued card), front_png_key, back_png_key, single_pdf_key, superseded_at,
first_printed_at, print_count.

### `print_job`
event_id, institute_id, created_by, layout (a4_9up_duplex, a4_9up_fronts, a4_9up_backs, cr80_single, png_zip),
selection (new, all, selected, reissued), card_ids uuid[], file_key, created_at.

### `entry_slip` (paper entry slips — P1)
| Column | Type | Notes |
|---|---|---|
| event_id | FK | |
| serial | varchar(8) unique | `S-0142`, printed on the slip |
| token_id | varchar(12) unique | in the slip QR |
| status | enum | blank, bound, voided |
| registration_id | FK null | set when bound |
| valid_days | int2 | bitmask, default = day of issue |
| reason | enum null | walk_in, lost_card, correction |
| bound_by, bound_at, voided_by, voided_at, void_reason | | |

Partial unique index: one `bound` slip per registration.

### `gate_entry`
registration_id, card_version, event_day, device_id, staff_user_id, scanned_at, received_at,
credential (`card` | `slip`), slip_id null, result (admitted, reentry, denied_revoked, denied_day, denied_superseded, denied_slip, manual_override), override_reason, offline.

### `staff_user`
username, name, email, password_hash (argon2id), totp_secret_enc null, role, institute_id null (focal only), active, valid_until.
Roles: `super_admin`, `admin`, `focal_person`, `desk`, `gate`, `viewer`.

### `device`, `audit_log`, `otp`
As before: devices for gate/desk; append-only audit log (`registration.approve`, `seat.quota_change`, `institute.approve`,
`print_job.create`, `export.security_xlsx`, …); OTP codes hashed with expiry.

## Attendee code
- Institute route: `{EVENT}-{INSTITUTE_SHORT}-{NNNNN}-{C}` → `GTC27-QAU-00041-K` (sequence per institute).
- `C` = Luhn mod 36 check character.
- `institute.short_code` is unique, A–Z/0–9, ≤ 6 chars.

## Registration status machine
```
draft ─submit─▶ submitted ─approve (seat free)─▶ approved ─revoke─▶ revoked (seat freed)
                   │  │  ▲                        │
                   │  │  └─resubmit──┐            └─reissue─▶ approved (version+1)
                   │  └─request changes─▶ changes_requested
                   ├─waitlist (no seats)─▶ waitlisted ─seat frees─▶ submitted
                   └─reject─▶ rejected
any (by person) ─withdraw─▶ withdrawn (seat freed if approved)
```
