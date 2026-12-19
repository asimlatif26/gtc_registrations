# INSTITUTES_AND_FOCAL_PERSONS.md — Onboarding, seats, student approval, printing, hand-over

Core of the system (DECISIONS rounds 2–3). Universities **and colleges** each have **one focal person**, approved by the
admin, with **50 seats** by default. Students register with their institutional email through the focal person's link;
the focal person approves them, prints their cards and records hand-over.

## 1. Roles
| Role | Can do |
|---|---|
| `admin` | Approve institutes/focal persons, set seats, override approvals, approve walk-ins, everything else |
| `focal_person` | Institute profile, share registration link, approve/reject students, print cards, record hand-over, request seats |
| Student | Own registration only |

The focal person is the institute's only non-student attendee (P2).

## 2. Institute onboarding (`/institute/apply`)
| Section | Fields |
|---|---|
| Institute | Pick from list or add new (universities, colleges, research institutes): full name, short name (≤ 12 chars), short code for attendee codes (≤ 6, unique), type, city |
| Email domains | Listed by the focal person (P5), e.g. `qau.edu.pk`, `stu.qau.edu.pk`; admin can switch the email rule off for the institute (P4) |
| Lost & found | Address (≤ 3 lines) + office phone, printed on card back |
| Logo | PNG (transparent preferred, ≥ 600 px) or SVG |
| Card colour | Swatches suggested from the logo (§6) |
| Focal person | Title, name, designation, department, CNIC, official email, mobile, photo |
| Seats requested | Optional number + reason |

Email OTP → submit → **Pending admin approval**. Admin decides by judgement (S2) — no authorization letter.

On approval: seat quota (**default 50**, S1), colour confirmed, focal login created, registration link
`https://<domain>/join/QAU-7K3P` issued, focal person's card issued (no seat), welcome email.

**Focal person first (R6):** the application starts with the focal person's own account: full name and email,
confirmed with a 6-digit code. The form then asks about them (title, designation, department, ID, mobile) before the
institute they represent (name, short name/code, type, city, domains), lost and found, and seats.

**Entered by the organizers (R4):** for institutes that can't apply online, an admin uses **Institutes → Add institute
and focal person** (`/admin/institutes/new`): the focal person's email (no email code), then the same form, logo and
photo, then submit. It is approved on the usual review page, with the same result as above, including the focal
person's card. Audit-logged as `institute.admin_entry`.

One active focal person per institute (F6); admin can replace. Institutes and focal persons carry over to future events (re-confirmed per event).

## 3. Seats
- **Only students use seats** (G2). The focal person does not.
- Seats used = approved students. Revoke/withdraw frees a seat.
- Approval blocked when full (DB row lock). Extra students → waitlist.
- Admin changes quota any time (not below used). Focal person can request more seats.

## 4. Student registration
1. Focal person shares the link (or join code) with students.
2. Student enters **any email** (DECISIONS Q1) → OTP. Emails at the institute's domains or their subdomains are marked
   "institutional" in the focal queue; the admin can switch strict checking on per institute.
3. Form: personal details, CNIC or **B-Form** (under 18), **enrollment/registration number**, department, programme, semester,
   days attending, photo, **student ID card image** (front).
4. Status **Pending focal approval**. Registration and focal approval both close **10 Jan 23:59 PKT** (S3).
5. Duplicate checks: same CNIC/B-Form per event; same enrollment number within an institute.

## 5. Focal person dashboard (`/institute`) — web portal, works on laptop and phone
1. **Overview** — seats `38 / 50 used`, pending, waitlist; approved / printed / **handed over** counts; registration link + printable A4 poster with the link's QR; deadline countdown.
2. **Pending** — photo, name, enrollment number, department, programme, **student ID card image (click to enlarge)**, email.
   Actions: Approve (if seats), Reject (reason), Request changes (e.g. clearer ID card or photo), Waitlist. Bulk approve up to seats left.
3. **Approved** — list with printed / handed-over status; revoke (frees seat); request re-issue from admin.
4. **Waitlist** — in order; moves to Pending when a seat frees.
5. **Print cards** — §7.
6. **Hand-over (required, G5)** — mark each card handed over: tick in the list, or **scan the printed card's QR** with the phone camera (confirms it's the current version and the right institute). Shows "not yet handed over" list. Admin sees per-institute progress; reminder email on 15 Jan for any not handed over.
7. **Institute profile** — address, phone, logo, email domains (changes after printing warn that reprints are needed).
8. **Seat requests**.
9. **Export** — own students list (Excel, no CNIC).

Focal person sees CNIC/B-Form **last 4 digits only**.

## 6. Institute colour
Auto-suggested from logo: Lab k-means (k=5, ignore transparent/near-white/near-black), rank by share × chroma, darken until white
text reaches contrast 4.5:1, CIEDE2000 warning if ΔE < 15 to another active institute; admin confirms. Logo and large short name
on every card keep institutes distinguishable even when colours are similar.

## 7. Printing (F7, K3 — hard card only)
Card files are generated on approval and available **only to the focal person (and admin)**; students don't receive them.
| Option | Output |
|---|---|
| A4, 9 per sheet | Duplex PDF (backs mirrored for long-edge flip), fronts-only + backs-only PDFs, crop marks |
| Alignment test page | Check front/back alignment on the institute's printer |
| Single CR80 | For PVC card printers |
| PNG ZIP | 300 DPI images |

Selection: new since last print (default), all, selected, re-issued only. Each print logged; cards marked printed.
Re-issued cards show a small version marker; the old card is rejected at the gate.

## 8. Deadlines
| Date | What |
|---|---|
| M1 (≈ 24 Dec, depends on hosting) | Institute applications open |
| ≈ 27 Dec | Student registration opens for approved institutes |
| 10 Jan 23:59 | Registration **and** focal approval close |
| 11–18 Jan | Printing and hand-over; reminders on 15 Jan |
| 19–21 Jan | Event |
