# REQUIREMENTS.md — What the system must do

Organizer answers: `DECISIONS.md`. Institute details: `INSTITUTES_AND_FOCAL_PERSONS.md`.

## 1. Goals
1. Institutes (universities **and colleges**) join through one **focal person** each, approved by the admin; each institute gets **50 seats** by default (admin can change).
2. Students register with their **institutional email** using the focal person's registration link, upload their **student ID card** and give their **enrollment/registration number**; the focal person approves them within the seats.
3. Every approved person gets a **printed card** in their institute's colour with institute logo, photo, details, lost & found address and a signed QR. **Only printed cards are accepted**, except **paper entry slips** issued at the help desk (P1).
4. Focal persons **print** their institute's cards and **record hand-over** in the dashboard.
5. Assigned personnel scan cards at the **single exhibition gate** with an Android app; the scan shows the attendee's full details.
6. Public `/verify` page for anyone to check a card's validity.
7. Security gets an Excel list (no photos).
8. Data kept for future conferences.

## 2. Participant types
| Code | Category | Registers via | Approved by | Uses seat | Printed by |
|---|---|---|---|---|---|
| `FP` | Focal Person | Institute application | Admin | No | Institute |
| `ST` | Student | Registration link (join code) + institutional email | Focal person | **Yes** | Institute |

Only these two categories exist (P2, P3). Government officials, faculty/staff, organizing team and guests: **out of scope**.
Walk-ins, lost cards and corrections on event days get a **paper entry slip** (P1).

## 3. Information collected
### Everyone
Title (opt), full name (as on ID), name for card (opt), gender, nationality, CNIC / **B-Form** (under 18) / passport number
(13-digit format check, unique per event; number only), mobile, email (OTP-verified), city, photo, days attending.

### Students (additional)
| Field | Required | Notes |
|---|---|---|
| Institutional email | ✓ | Domain must match the domains the focal person listed (P5); admin can switch the rule off per institute (P4) |
| Enrollment / registration number | ✓ | Shown to focal person and at the gate |
| Student ID card image | ✓ | Front side, JPEG/PNG/PDF ≤ 5 MB; for focal person verification |
| Department, programme, semester/year | ✓ | |

### Focal Person
Designation, department, official email, plus institute details (logo, lost & found address, phone, email domains, colour).

Not collected: father's/husband's name, CNIC images, fees, abstracts. One-line notice on every form (D4):
"Your details are shared with your institute's focal person and event security, and kept by the organizers for future conferences."

## 4. Flows
1. **Institute onboarding** — focal person applies → admin approves (seats = 50 default, colour) → registration link issued.
2. **Student registration** — opens focal person's link → institutional email + OTP → form + ID card upload → pending.
3. **Approval** — focal person checks ID card and enrollment number → approve (seat used) / waitlist / request changes / reject. Deadline **10 Jan 23:59** for both registration and approval.
4. **Card** — rendered on approval; **not sent to the student** (K3). Student sees "Approved — collect your card from your focal person".
5. **Printing** — focal person prints from the dashboard.
6. **Hand-over** — focal person records each hand-over (required, G5).
7. **Gate** — scan → full details + photo → admit. Re-entry allowed silently (E4).
8. **Help desk** — exceptions (DESK_OPERATIONS.md); walk-ins approved by admin (S5); paper entry slips for walk-ins, lost and corrected cards.
9. **Corrections** — admin re-issues; old QR rejected; new card must be printed.

## 5. Card
Front: event logos (CDA, HEC, QAU — QAU shown once if the institute is QAU), institute logo, title/dates, photo, name,
programme/designation, institute short name band in institute colour, category, code, valid days.
Back: QR, code, rules, verify URL, institute lost & found address.

## 6. Admin features
Institute applications; seats (default 50, change any time ≥ used); colour; replace/suspend focal person; override any approval;
walk-in approval; reports (seats, approved, printed, handed over, entered — per institute); security Excel; staff accounts; audit.

## 7. Notifications (email only)
Focal: application decision + link, seat changes, daily pending digest, deadline reminder (8 Jan), hand-over reminder (15 Jan).
Students: OTP, submitted, approved ("collect from focal person"), waitlisted, changes requested, rejected, event reminder.

## 8. Non-functional
Up to 100+ institutes, 5,000 registrations; one gate, peak 300 arrivals/30 min; seat limits safe under concurrency;
gate app offline-capable; everything except the gate app is a web portal working on phone and laptop.
**Development is local only for now** (I5).

## 9. Out of scope
Government officials, faculty/staff, organizer/guest cards, payments, accommodation, abstracts, certificates, SMS, digital cards, bulk list import (future).
