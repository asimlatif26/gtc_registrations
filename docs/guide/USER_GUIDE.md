# GTC 2027 Registration System: User Guide

Greening the Capital Conference, 19–21 January 2027, Gandhara Citizen Club, F-9 Park, Islamabad.

This guide explains how to use the registration system, step by step, for everyone who touches it. Find your role
and read that part; you don't need the rest.

| You are | Read | You work in |
|---|---|---|
| An organizer (admin) | [Part A](#part-a--organizers) | `/admin` |
| A focal person for an institute | [Part B](#part-b--focal-persons) | `/institute` |
| A student | [Part C](#part-c--students) | `/join` and `/me` |
| Help desk staff on event days | [Part D](#part-d--help-desk) | `/desk` |
| Gate staff on event days | [Part E](#part-e--gate) | Gate app (or `/gate`) |
| Anyone who found a card | [Part F](#part-f--checking-a-card) | `/verify` |

> In this guide `<site>` means the website address. For local testing it is `http://localhost:3000`.

---

## How it works in one minute

1. **Institutes register** with one **focal person** (or the organizers enter them). The organizers approve the
   institute and give it a number of **student seats** (50 by default).
2. On approval the focal person gets an email to set their password, plus their institute's **registration link**
   (for example `<site>/join/QAU-7K3P`). The focal person's own card is issued at the same moment.
3. **Students** open that link, confirm their email with a 6-digit code, fill in their details, upload a photo and
   their student ID card, and submit.
4. The **focal person approves** students (up to the seat limit). Each approved student gets a card.
5. The focal person **prints the cards** from the dashboard and **hands them over**, recording each hand-over.
6. On event days, **gate staff scan** each card with the gate app. The **help desk** handles walk-ins, lost cards
   and wrong details with paper entry slips.

Only **printed** cards are accepted at the gate. Screenshots of a card are not.

### Key dates

| Date | What happens |
|---|---|
| 24 Dec 2026 | Institute applications open |
| 27 Dec 2026 | Student registration opens |
| 10 Jan 2027, 23:59 | Student registration and focal person approvals close |
| 11 Jan 2027 | Security list goes to the venue security (super admin) |
| 19–21 Jan 2027 | Conference days |

---

## Part A — Organizers

### A1. Signing in

Open `<site>/admin/login` (or the **Organizers** link at the bottom of the home page), enter your username (your
email) and password, then **Sign in**. The top bar has: **Institutes, Seats, Registrations, Walk-ins, Slips, Staff,
Exports** and **Sign out**.

If you don't have a password yet, use the link in your welcome email (see [A8](#a8-staff-accounts)).

![Institutes list](img/10-admin-institutes.png)

### A2. Registering an institute and its focal person

There are two ways. Both end with the same result: an approved institute, a focal person who can sign in, and the
focal person's card issued.

#### Way 1: the focal person applies online (normal route)

Send the focal person to `<site>/institute/apply` (the **Register your institute** button on the home page). Every
focal person registers themselves first and then names the institute they represent:

1. **Create your focal person account**: enter **Your full name** (e.g. *Dr. Qasim Hayat*) and **Your email**
   (official or personal), click **Send code**, and type the 6-digit code from the email.
2. Fill in the form (their name is already filled in from step 1):
   - **1. About you (focal person)**: title, name, designation, department, CNIC or passport number, mobile.
   - **2. Your institute**: **Institute name** (pick it from the list if it appears), **Short name on card** (up to
     12 characters, e.g. NUST), **Short code** (2–6 letters/digits, used in card numbers), type, city, and
     optionally **Student email domains** (e.g. `nust.edu.pk`).
   - **3. Lost and found**: the address and office phone printed on the back of every card.
   - **4. Seats (optional)**: if they need more than 50 seats, how many and why.
3. Click **Save and continue**, then upload the **Logo** (PNG with a transparent background, at least 600 px, or
   SVG), pick one of the suggested card colours, and upload **Your photo** (passport style; it goes on their own
   card).
4. Click **Submit for approval**.

The application then appears under **Institutes → Waiting for review**. Continue with [A3](#a3-reviewing-and-approving-an-institute).

![Register your institute: first step](img/02-apply-email.png)

#### Way 2: you enter it yourself (for institutes that can't apply online)

1. Go to **Institutes** and click **Add institute and focal person**.
2. Enter the **Focal person's full name** and **email** (their sign-in; any email works). Click **Continue**.
   No email code is needed; this step is recorded in the audit log under your name.
3. Fill in the same form as in Way 1 (about the focal person, institute, lost and found, seats), click **Save**, then upload
   the institute logo, pick a colour and upload the focal person's photo.
4. Click **Submit for approval**, then **Review and approve**. This opens the review page (A3).

If you stop half-way, enter the same email again later: the saved draft opens where you left it.

![Add institute and focal person](img/11-admin-new.png)

### A3. Reviewing and approving an institute

Open the institute from **Institutes → Waiting for review**. Check the institute details, the focal person's photo
and the logo. Then, in the **Approve** box:

1. **Student seats**: 50 by default. Enter more if they asked for more and you agree. You can change it later.
2. **Card colour**: their pick is pre-selected. The system checks that white text is readable
   (**White text contrast … (OK)**) and warns if another institute already has a similar colour.
3. **Note to the focal person (optional)**.
4. Click **Approve with N seats**.

Approving does all of this at once:

- creates the focal person's sign-in and emails them a **set-password link** (valid 7 days), their **registration
  link** and join code;
- **issues the focal person's own card** (it uses no seat);
- opens student registration for the institute.

Instead of approving you can write a **Reason** and click **Request changes** (they fix and resubmit) or **Reject**.
Both email the applicant.

![Reviewing an application](img/12-admin-review.png)

After approval, the same page lets you:

- **New join code**: if the link has been shared too widely. The old link stops working at once; students already
  registered are not affected.
- **Student seats** + **Save seats**: raise or lower the quota (not below the seats already used).
- **Card colour** + **Save colour**: only new and re-issued cards change; cards already issued keep their colour.
- **Strict email rule**: off by default, so students may use any email and those at the listed domains are just
  marked "institutional". Switch it on only if the institute insists on institutional emails; it needs at least one
  domain listed.
- **History**: everything that happened to this institute, with times.

![An approved institute](img/12b-admin-institute-approved.png)

### A4. Seats and seat requests

**Seats** shows every institute: seats used, pending, waitlist, changes asked, printed, handed over, and the quota
(edit it in place and click **Save**). "Handed over" turns amber when fewer cards have been handed over than approved.

Focal persons can ask for more seats from their dashboard. Requests appear at the top under **Seat requests**: enter
how many to **Grant** (and a note if you like) and click **Grant N**, or **Decline**. The focal person is emailed
either way.

![Seats](img/14-admin-seats.png)

### A5. Registrations: everyone who registered

**Registrations** lists every participant who has submitted (students and focal persons; focal persons have a
**focal** tag), sorted by name, 100 at a time (**Load more** for the rest).

- Narrow the list with **All institutes**, **All statuses**, or search by name, email, attendee code or enrollment
  number. **Clear** resets the filters.
- **Re-issue requests** from focal persons ("card has wrong details") are shown first.

Actions on each row:

| Button | When | What it does |
|---|---|---|
| **Approve** | Pending or waitlisted | Approves on the focal person's behalf (seat limit still applies) and emails them |
| **Card JPEG** | Approved | Downloads the front and back as 300 DPI JPEGs (zip). Counts as printing the card |
| **Re-issue** | Approved | Asks for a reason, makes a new card version; the old card scans red "Replaced". The focal person is emailed to reprint it (**Re-issued cards only** on their print page) |
| **Revoke** | Approved | Asks for a reason, cancels the registration, frees the seat; the first waitlisted student goes back to Pending |

The focal person's own card can only be re-issued or revoked here, by an organizer.

![Registrations](img/13-admin-registrations.png)

### A6. Walk-ins

On event days the help desk can enter people who turn up without registering. They appear under **Walk-ins**. Click
**Approve** (seat limits apply); the help desk then gives them a paper entry slip.

### A7. Paper entry slips

Paper slips are used for walk-ins, lost cards and cards with wrong details. Each slip has its own QR but belongs to
nobody until the help desk binds it to a person, so a lost blank slip is useless.

1. **Make new slips**: enter how many (up to 400) and click **Make slips**.
2. **Download for printing (4 per A4)**: enter the serial range (e.g. `S-0001` to `S-0100`) and **Download PDF**.
   Print on coloured paper and give them to the help desk.
3. **After the event**: **Void all blank slips**, so unused slips scan red.

![Paper entry slips](img/16-admin-slips.png)

### A8. Staff accounts

**Staff** creates accounts for help desk and gate staff (and for other organizers).

1. Enter **Email (username)**, **Name**, **Role** (Gate, Help desk, Admin) and optionally **Valid until**, then
   **Create**.
2. The person gets an email with a set-password link (valid 7 days). Until they use it, the status shows
   "waiting for password".
3. **Deactivate** signs the person out everywhere. A deactivated gate account also wipes the gate app on that
   phone at its next sync.

Only a **super admin** can create or deactivate admins. Nobody can deactivate themselves or the last super admin.

> The **Viewer** role can be created but has no screens yet, so don't use it for now.

![Staff accounts](img/15-admin-staff.png)

### A9. Security export (super admin only)

**Exports → Make security export** builds the Excel list of all approved attendees with full CNIC / B-Form /
passport numbers, for the venue security. The file is password-protected; the password is **shown once**, and
**Download file (one time)** works once. Every export is audit-logged. Other admins see the page but can't export.

---

## Part B — Focal persons

### B1. Getting your account

- **You apply**: go to `<site>/institute/apply` and follow the steps in [A2, Way 1](#way-1-the-focal-person-applies-online-normal-route).
- **Or the organizers enter your institute for you.**

Either way, when the organizers approve your institute you get an email with:

- a link to **set your password** (valid 7 days; at least 10 characters);
- your institute's **registration link** and **join code** for students;
- the sign-in address.

Sign in at `<site>/institute/login` with your email and password. After 5 wrong passwords the account locks for a
while.

Your own conference card is issued automatically when your institute is approved; it uses no student seat.

### B2. Your dashboard

![Focal person dashboard](img/30-focal-dashboard.png)

- **Seats**: how many are used, left, pending and waitlisted, and when approvals close. **Need more seats?** sends a
  request to the organizers (one request at a time).
- **Registration link for your students**: **Copy** it and share it with your students (WhatsApp, email, notice
  board). **Poster** prints an A4 poster with a QR code to the link. If the link has spread too far, **Make a new
  one**; the old link stops working, and students already registered are not affected.
- Buttons at the top: **Print cards**, **Hand-over**, **Poster**, **Institute profile**, **Export students** (Excel).

### B3. Approving students

Students appear under **Pending** once they submit. Click a student to see their photo, details and **student ID
card**. Check that the name, photo and enrollment number match the ID card.

| Button | What it does |
|---|---|
| **Approve** | Uses one seat, issues the student's card and emails them |
| **Approve selected** | Approves all ticked students; anyone beyond the seat limit is skipped |
| **Waitlist** | No seat now; the student moves back to Pending if a seat frees up |
| **Request changes** | Tell the student what to fix (e.g. a clearer photo); they resubmit |
| **Reject** | With a reason the student sees |
| **Cancel approval** | For approved students: frees the seat; the first waitlisted student goes back to Pending |
| **Card has wrong details** | For approved students: asks the organizers to re-issue the card |

Emails marked **personal email** are allowed; it's just a hint for you. All decisions close on **10 January 2027**.

For an approved person you can also **Download card (JPEG)** (front and back, 300 DPI; this counts as printing it).

### B4. Printing cards

Open **Print cards**.

1. **First time on this printer?** Click **Make alignment test page**, print it double-sided on the paper you will
   use, and hold it to the light: each number on the back should sit behind the same number on the front.
2. **Make the card file**:
   - **Layout**: *A4, 9 cards per sheet, double-sided* suits most office printers (flip on the long edge). Without
     double-sided printing, print *fronts only*, put the sheets back in, then *backs only*. There are also single
     cards for PVC card printers, and PNG or JPEG images (zip) for a print shop.
   - **Which cards**: new cards (not printed yet), all approved students, or re-issued cards only.
   - **Order** and **Cutting** (paper cutter with no gaps, or scissors with 3 mm gaps).
3. Click **Make file**, wait for **Download**, and print.

Making a file marks those cards as printed. Your own card is included among the approved cards.

![Print cards](img/31-focal-print.png)

### B5. Handing over cards

Every card must be recorded as handed over. Open **Hand-over**:

- **Start camera** and scan each card as you give it out, **or**
- under **Printed, not handed over**, tick the students and click **Mark handed over**.

Only printed cards can be handed over. The page warns you if a card belongs to another institute, is an old
version, or is a paper slip.

![Hand-over](img/32-focal-handover.png)

### B6. Institute profile

**Institute profile** edits the lost-and-found address and office phone (printed on the back of cards) and your
student email domains. Changes affect new and re-issued cards only. To change the logo, colour or name, contact the
organizers.

---

## Part C — Students

1. **Open your institute's registration link** (from your focal person or their poster). Or go to `<site>/join`
   and type the join code, e.g. `QAU-7K3P`.
2. **Enter your email** (any email you check) and click **Send me a code**. Type the 6-digit code from the email.
3. **Fill in your details**: full name as on your ID, name on card (optional), CNIC / B-Form (under 18) / passport,
   mobile, enrollment number, department, programme, semester, and the **days you will attend**. Click
   **Save and continue**.
4. **Upload your photo**: recent, facing the camera, plain light background, no sunglasses or caps (JPEG or PNG).
5. **Upload your student ID card** (front). Only your focal person sees it.
6. Click **Submit for review**.

![Student registration](img/20-join.png)

To check your status later, go to `<site>/join` → **Check your registration** and sign in with your email again.

| Status | Meaning |
|---|---|
| Pending review | Waiting for your focal person |
| Waitlisted | Seats are full; you move up if one frees |
| Changes requested | Read the note, fix it, and click **Send again for review** |
| Approved | Collect your **printed** card from your focal person. Screenshots are not accepted at the gate |
| Not approved / Cancelled | See the note, or contact your focal person |

You can edit your details only before submitting or when changes are requested. **Withdraw** gives up your place
(this can't be undone).

---

## Part D — Help desk

Open `<site>/desk` on a laptop or phone with mobile data and sign in with your help desk account.

![Help desk](img/50-desk.png)

### D1. Finding a person

Type a CNIC / B-Form, card code, enrollment number or name (at least 3 characters) and click **Search**, or click
**Scan card**. You'll see their status, card version, whether it was printed and handed over, any paper slip, and
their focal person's phone number. Always compare the ID number with the person's physical ID card.

- **Record hand-over (CNIC checked)**: for people collecting a printed card at the desk.

### D2. Issuing a paper entry slip

For lost cards, cards with wrong details, and approved walk-ins:

1. Find the person, click **Issue paper slip**.
2. Choose the **Reason**. For a **lost card**, first ask an organizer to **Re-issue** the card (A5), so the lost card scans red. Don't use **Revoke**: that cancels the whole registration.
3. Choose the day it is **Valid on** (today by default).
4. Scan the blank slip's QR, or type its serial (e.g. `S-0142`), and click **Bind slip**.
5. Write the name, institute and last 4 digits of the CNIC on the slip, tick the day, and sign it.

One active slip per person: a new slip cancels the previous one. Only approved people can get a slip.

### D3. Walk-ins

On the **Walk-in** tab choose the **Institute**, enter the person's email and details, **Save walk-in**, then upload
their photo and student ID card. An organizer approves it under **Walk-ins** (A6); then find the person (D1) and
issue a slip (D2).

---

## Part E — Gate

### E1. Before the event

- Get the **GTC Gate** app installed on your Android phone from the organizers (or use `<site>/gate` in a browser as
  a backup; the web version needs mobile data all the time).
- Keep the phone **PIN-locked**. If it is lost, tell the organizers at once so they can deactivate your account; the
  app wipes itself.
- Sign in once **with internet**: the app downloads the attendee list and photos, then works **offline**. It syncs
  every 2 minutes when online and uploads queued entries when the connection returns.

### E2. Checking people in

1. Scan the QR on the card or slip (or type the card code and click **Check**; then check the photo very carefully).
2. **Compare the photo with the person's face.**
3. Act on the colour:

| Result | What to do |
|---|---|
| **Green: Valid** | Click **Admit**. "Re-entry" means they already came in today; that's fine |
| **Amber** (e.g. not registered for today) | Don't admit; send them to the help desk |
| **Red** (replaced, revoked, not valid, voided slip, etc.) | Click **Deny**; send them to the help desk |

Organizers signed in on the gate can use **Supervisor override (logged)** with a reason. Every override is recorded.

The gate app clears all its data automatically after 21 January.

![Gate (web backup)](img/51-gate-web.png)

---

## Part F — Checking a card

Anyone can check a card at `<site>/verify` (**Check a card** on the home page): scan the QR with the camera or type
the card code. The page says whether the card is valid and which institute it belongs to. It never shows the
person's name, photo or ID. If you found a card, return it to the address on its back.

![Check a card](img/40-verify.png)

---

## Appendix — Local testing

| What | Address |
|---|---|
| Website | `http://localhost:3000` |
| Organizers | `http://localhost:3000/admin/login` |
| Focal persons | `http://localhost:3000/institute/login` |
| Help desk / Gate | `http://localhost:3000/desk`, `/gate` |
| **Mailpit** (test inbox: every email the system sends, including codes and set-password links) | `http://localhost:8025` |

On the local system no email leaves the computer: open Mailpit to read sign-in codes and welcome emails. Test
accounts are made under **Staff** (A8). Use only made-up people and institutes when testing.
