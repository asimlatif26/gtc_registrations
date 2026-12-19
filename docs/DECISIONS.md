# DECISIONS.md — Organizer answers

Six rounds so far. Later rounds override earlier ones. Current state of each topic is in the **Active** column.

---

## Round 6 — Event-day setup (19 Dec 2026)
| # | Answer | Effect |
|---|---|---|
| R1 | Gate APK is **built locally with the Android SDK, in a separate Docker build environment** (no Expo account, nothing installed on the host) | `apps/scanner/build/build-apk.sh`; release key kept outside git (VERIFIER_APP.md §9) |
| R2 | Staff login: **keep password + 5-try lockout for now** | TOTP not added; may be revisited before the event |
| R3 | Public /verify: **keep the rate limit only for now** (20 checks per IP per hour) | No CAPTCHA provider |
| R4 | **Focal persons get a card either way:** they register themselves (`/institute/apply`) or an admin enters the institute and focal person manually | `/admin/institutes/new`; card issued when the institute is approved (G3) |
| R6 | **Every focal person registers themselves first** (full name + email, email code), then names the institute they represent | `/institute/apply` step 1 "Create your focal person account"; admin entry also asks name + email |
| R7 | Local demos may set `GATE_TODAY_OVERRIDE` so the gate treats a conference day as today | Ignored when `APP_ENV=production` |
| R5 | **Student email domains are optional** at application; any email is accepted | The strict per-institute rule can only be switched on once domains are listed |

---

## Round 5 — Student registration (19 Dec 2026)
| # | Answer | Effect |
|---|---|---|
| Q1 | Students may register with **any email, including personal** ones | Replaces S6. No domain check by default; `require_institutional_email` defaults off (admin can still switch strict checking on per institute). Emails at a listed domain **or any subdomain** are marked "institutional" for the focal person |
| Q2 | Student ID card image is **required, JPEG or PNG** | No PDF; WEBP also refused |

---

## Round 4 — Final open items (18 Dec 2026, 19:11)
| # | Answer | Effect |
|---|---|---|
| P1 | Cards needed on site (walk-ins, lost, corrected): **paper entry slip**, as an exception to hard-card-only | Pre-printed blank slips with signed QRs, bound to a person at the desk by scanning — no printer needed at the venue (DESK_OPERATIONS.md §2) |
| P2 | Non-student attendees: **focal person only** | **University Representative category removed.** Categories are only Focal Person and Student |
| P3 | Organizing team / guest cards: **not allowed** | OR/GU removed; no admin-created cards, no organizer theme |
| P4 | Institutional email rule: **admin can toggle** it per institute | `institute.require_institutional_email`, admin-only switch |
| P5 | **Focal person lists the email domains** | Entered at application, editable in the institute profile |

*P2 confirmed (18 Dec, 19:16):* the focal person is the only non-student attendee per institute; faculty/staff do not register.

---

## Round 3 — Confirmations (18 Dec 2026, 18:51)

### Round-2 assumptions
| # | Answer | Effect |
|---|---|---|
| G1 | **Government officials are out of scope** | `GO` category and direct registration removed (OR/GU later removed too — P3) |
| G2 | **Only students use seats** | `ST` uses seats (UR later removed — P2) |
| G3 | Focal person gets a card, no seat | Confirmed |
| G4 | B-Form accepted. Students **upload their university/college ID card** and give their **enrollment/registration number**. Focal person shares the registration link; each student registers with their own email | Student card image + enrollment number required for students |
| G5 | **Hand-over must be recorded** in the dashboard | Required step for focal persons; tracked per card; reported to admin |
| G6 | Help desk for exceptions only | Confirmed |

### Institutes and seats
| # | Answer | Effect |
|---|---|---|
| S1 | Default seat quota **50**, admin can update later | `seat_quota` default 50 |
| S2 | Focal person approval by **admin judgement** (no authorization letter) | No letter upload |
| S3 | Focal approval deadline **10 Jan** (same as registration) | `focal_approval_closes_at = registration_closes_at` = 10 Jan 23:59 PKT |
| S4 | Separate focal person for each institute **or college** | Colleges and other institutes can apply, each with its own focal person |
| S5 | Walk-ins at the venue approved by **admin** | Admin approves walk-ins (seat rules still apply for students) |
| S6 | Students must register with an **institutional email** | Student email domain must match the institute's registered domain(s) |

### Card
| # | Answer | Effect |
|---|---|---|
| K1 | Asim reviews the card design | Design sign-off owner |
| K2 | QAU logo shown **once** when the institute is QAU | Template hides duplicate logo |
| K3 | **Only the printed (hard) card** is accepted — no digital card (exception: paper entry slip, P1) | Students are not sent card files; card files live only in the focal dashboard |
| K4 | Printing is up to the focal person; **scanning the QR at the gate must show everything** about the attendee | Gate app shows full details from its synced roster (online or offline); QR itself still carries no personal data (C4) |

### Event day
| # | Answer | Effect |
|---|---|---|
| E2 | **No printer** at the help desk | Resolved by pre-printed paper entry slips (P1) |
| E3 | Desk internet: **mobile data** | Desk console runs online over mobile data; offline cache kept as backup |
| E4 | Re-entry: **silent allow with card** | Same-day re-entry is GREEN (logged, no warning) |

### Infrastructure and data
| # | Answer | Effect |
|---|---|---|
| I5 | Infrastructure to be finalised; **development local only for now** | Build and test on docker-compose locally; deployment tasks wait |
| D4 | One-line data notice: **add it** (recommended) | Notice added to all forms |
| D5 | Security Excel: **no photos** | Photos sheet removed |

---

## Round 2 — Institutes and focal persons (18 Dec 2026, 18:03)
| # | Answer | Active |
|---|---|---|
| F1 | Focal persons per institute | ✓ |
| F2 | Admin approves focal persons | ✓ |
| F3 | 50–100 seats per institute, admin-controlled | ✓ (default 50 — S1) |
| F4 | Students register with institute/focal person ID | ✓ (join code + institutional email — S6) |
| F5 | Focal person approves students within seats | ✓ |
| F6 | One focal person per institute | ✓ |
| F7 | Institutes print their own cards from the dashboard | ✓ |
| F8 | Institute logo on the card | ✓ |
| F9 | Institute's lost & found address on the card | ✓ |
| F10 | Distinct colour per institute from its logo/profile | ✓ |

---

## Round 1 — General (18 Dec 2026, 16:33)
| # | Answer | Active |
|---|---|---|
| A1 | Only registered participants, no fixed list | ✓ |
| A2 | No budget yet | ✓ |
| A3 | Admin approves; organizers print | ✗ replaced by F5/F7 |
| A4 | No father's/husband's name | ✓ |
| A5 | CNIC number only, no CNIC images | ✓ (student ID card image is now required — G4) |
| A6 | Free | ✓ |
| A7 | No cap per university | ✗ replaced by F3 |
| A8 | Abstracts separate | ✓ |
| A9 | No focal persons | ✗ replaced by F1 |
| A10 | Bulk lists maybe later | ✓ |
| A11 | No accommodation | ✓ |
| A12 | Exhibition participants only | ✓ |
| C2 | Logo permission (CDA, HEC, QAU) | ✓ |
| C3 | Design approval later | ✓ (owner: Asim — K1) |
| C4 | No names in QR | ✓ |
| C7 | Public verify page | ✓ |
| V1 | Deadline 10 Jan, then on-site | ✓ (walk-ins need a card solution — OPEN_QUESTIONS) |
| V2 | One gate | ✓ |
| V3 | Apps only for assigned personnel | ✓ |
| V4 | Internet uncertain | ✓ (desk on mobile data — E3) |
| V5 | Security Excel | ✓ (no photos — D5) |
| I4 | No SMS | ✓ |
| D1 | No consent text | ✓ (one-line notice added — D4) |
| D2 | Keep data indefinitely | ✓ |
| D3 | Reuse for future conferences | ✓ |
| E1 | No certificates | ✓ |

---

## Technical decisions
| ID | Decision | Status |
|---|---|---|
| T1 | FastAPI + Postgres; Next.js web portal; Android app for gate | Accepted (see VERIFIER_APP.md §1 for why) |
| T2 | Ed25519-signed QR, no personal data | Accepted |
| T3 | Gate APK installed directly on assigned phones; web `/gate` page as backup | Proposed |
| T4 | CR80 portrait card; A4 9-up and PVC layouts | Proposed |
| T5 | One signing key per event | Proposed |
| T6 | Seat limits enforced with DB row locks | Accepted |
| T7 | Institute colour auto-suggested from logo, admin confirms | Proposed |
| T8 | Hand-over not marked → gate shows a note (not a block); configurable to amber | Proposed |
