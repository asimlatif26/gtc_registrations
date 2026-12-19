# OPEN_QUESTIONS.md — Still open (after round 4)

🔴 blocks work now · 🟠 needed by 2 Jan · 🟢 can wait

## Paper entry slips
- 🟠 How many blank slips to print (proposal: 300) and what paper colour?
- 🟢 Can a walk-in student come from an institute that **isn't onboarded**, or only from approved institutes (current plan: approved institutes only)?

## Card
- 🟠 Asim to review and sign off the card design (K1) — target 2 Jan
- 🟢 Recommended stock to tell institutes (card stock vs paper in badge holders)

## Gate
- 🟢 Card not marked handed over: admit with a note (current) or amber?

## Infrastructure (development is local for now)
- 🟠 Domain, hosting (Pakistan), email provider — needed before institute applications open publicly. **Each day past ~22 Dec delays M1 (24 Dec).**

## Foundation guesses (18 Dec, please confirm)
- 🟢 Next.js 16 and Expo SDK 58 (current releases) instead of the Next.js 15 named earlier.
- 🟢 SeaweedFS for local S3 storage (MinIO stopped publishing community Docker images) and Mailpit instead of MailHog (same ports).
- 🟢 Gate app Android package id `pk.gtcconference.gate` is a placeholder until the domain is chosen.
- 🟢 Event row seeded with applications opening 24 Dec 00:00 PKT and student registration 27 Dec 00:00 PKT.
- 🟠 `gtc27a` offline backup: proposal is two encrypted USB copies held by two different organizers. Who holds them?

## Institute onboarding (built 18 Dec, guesses to confirm)
- 🟠 Logos: only PNG and SVG are accepted (spec). Should JPEG logos be accepted too? Opaque PNGs on a white background currently get the white removed automatically, with a "check the preview" warning.
- 🟠 The email the applicant verifies with the code becomes the focal person's official email and login username. OK, or should they be able to give a different official email?
- 🟢 Join codes look like `QAU-7K3P` (short code + 4 characters without 0/O/1/I/L). Rotating a code stops the old link immediately.
- 🟢 When a logo has no usable colour (black/white/grey only), the suggested card colour is conference green `#1F5F3A`.
- 🟢 Admins can't edit an application directly; they send it back with "Request changes" and the applicant edits it.
- 🟢 A rejected institute can be applied for again (by anyone with a new email); the earlier history is kept.

Not done yet in this slice (tracked in PLAN.md): staff TOTP (password only for now), the focal person's own card at approval (phase 3), photo face/blur checks (`services/photo.py`), short-lived signed URLs for logos and photos (served through the API for now), the real HEC institute list (loader script is ready).

## Card front layout (18 Dec, photo moved to centre)
- 🟢 Photo centred; institute logo in a white 8 × 8 mm chip in the colour band next to the short name (CARD_DESIGN.md §3). **Approved 18 Dec** from rendered previews (front + back, official CDA/HEC/QAU logos). Still to confirm: real lost-and-found phone numbers, verify domain.

## Student registration (built 18 Dec, guesses to confirm)
- ✅ Answered 19 Dec (DECISIONS Q1/Q2): any email accepted; subdomains count as institutional; ID card JPEG/PNG required.
- 🟢 When a seat frees, the earliest waitlisted student goes back to **Pending** for the focal person to approve (nobody is approved automatically), per the status machine.
- 🟢 The student's sign-in from the email code lasts 6 hours; after that they ask for a new code.
- 🟢 Attendee code check character is Luhn mod 36, so the docs' example `GTC27-QAU-00041-K` is really `GTC27-QAU-00041-X`.
- 🟢 A focal person can't also register as a student.

## Cards, hand-over and slips (built 19 Dec, guesses to confirm)
- 🟢 A card is issued (QR signed, institute details frozen) **at approval** (changed 19 Dec: every approved student has a card file). If that fails (name too long, signing key problem) the approval still goes through and the card is issued on first preview, print or download. Profile changes after that need a re-issue to show on the card.
- 🟢 Card JPEG downloads (one student, focal person or admin) count as printing: the card is marked printed and can be handed over. The on-screen preview does not count.
- 🟢 Only printed cards can be marked handed over; a re-issue clears the hand-over (the new card must be handed over).
- 🟢 The focal person's own card is created when the institute is approved (no seat) and is printed with the students' cards. Only organizers can change it.
- 🟢 A focal person can undo a mistaken hand-over tick (audit-logged).
- 🟠 Light institute colours (e.g. yellow): the band text switches to near-black, but small text drawn *in* the institute colour on white ("IF FOUND, PLEASE RETURN TO", the STUDENT badge, back bullets, photo frame) becomes hard to read. Darken the colour for those elements automatically, or leave as is? (seen in the print test, 19 Dec)
- 🟠 Test print still needed on 2–3 real office printers to confirm duplex alignment (PLAN phase 3). Test files: `uv run --with python-docx python -m app.scripts.print_test_docx --out ~/GTC_print_test/GTC_print_test.docx` (Word + matching PDFs, 9 sample cards + alignment pages).

## Event-day verification (built 19 Dec, guesses to confirm)
- 🟢 Public /verify: rate limit 20 checks per IP per hour; no CAPTCHA for now (DECISIONS R3).
- 🟢 /verify doesn't tell "revoked" apart from "expired" or "voided slip": all show "This card is not valid" (spec: same-shaped responses).
- 🟢 Gate/desk/admin login: password + 5-try lockout for now, no TOTP (DECISIONS R2).
- 🟢 At /gate, "Admit" is offered only on GREEN; AMBER/RED need a supervisor override with a reason (logged).
- 🟢 Gate app APK: built locally with the Android SDK (DECISIONS R1, VERIFIER_APP.md §9).
- 🟠 Gate app stores thumbnails in the app's private SQLite (Android sandbox) without an extra encryption layer; the session token is in the Android Keystore. Spec asks for encrypted thumbnails: add before the event or accept sandbox-only for 3 days?
- 🟢 The gate app wipes all attendee data on sign-out, when the account is deactivated (lost phone), and after 21 Jan.
