# CARD_DESIGN.md — Institute-themed card and self-printing

Draft design — **Asim reviews and signs off** (DECISIONS K1). Only the **printed card** is valid (K3); no digital card is sent to attendees. All visuals are HTML/CSS templates fed by
data, so changes don't need code changes. Cards are printed **by each institute** (F7).

## 1. Format
- CR80 portrait, **54 × 85.6 mm** — fits standard badge holders and PVC printers.
- 300 DPI → 638 × 1011 px; 2 mm bleed for PVC/single-card PDFs.
- Safe zone 3 mm; top 8 mm kept clear for lanyard slot/punch.

## 2. Theme per card
| Element | Source |
|---|---|
| Theme colour (header gradient, band) | `institute.colour_hex` |
| Institute logo | `institute.logo_key` |
| Institute short name | `institute.short_name` |
| Lost & found address | `institute.lost_found_address` + phone |
| Category | text label in a small tag: STUDENT or FOCAL PERSON |

The theme used is saved on the card (`card.theme_snapshot`) at issue time.

## 3. Front
```
┌───────────────────────────┐
│   [CDA]   [HEC]   [QAU]   │  event logos row (white strip), centred, evenly spaced
│   GREENING THE CAPITAL    │  header in institute colour, centred
│  19–21 JAN 2027 · F-9 ISB │
│       ┌───────────┐       │
│       │           │       │  photo 26 × 32.5 mm, horizontally CENTRED
│       │   PHOTO   │       │  (14 mm free on each side), thin white
│       │           │       │  frame + 0.5 mm institute-colour outline
│       └───────────┘       │
│        Ayesha Khan        │  name 11–13 pt, centred, auto-shrink, ≤ 2 lines
│   BS Botany · Semester 6  │  programme / designation, centred
│ ▓▓▓ (LOGO)  QAU ▓▓▓▓▓▓▓▓▓ │  band: institute colour; institute logo in a white
│                           │  rounded chip (8 × 8 mm) + SHORT NAME large, centred as a pair
│[STUDENT] GTC27-QAU-00041-K│  category tag + code
│        D1  D2  D3         │  valid-day boxes, centred
└───────────────────────────┘
```
The front is laid out on a single centre axis: event logos, title, photo, name and the logo + short-name pair all
centre on the card's vertical midline, so the card reads the same however a badge holder is cut or tilted.

**Logos on the front**
- **Event logos** (CDA, HEC, organizer QAU Dept. of Plant Sciences): one row in the white strip, each fitted into an
  equal box (max 15 × 6.5 mm, aspect kept), evenly spaced and centred. Keep this row below the 8 mm lanyard-slot zone
  if the holder is punched; otherwise it may sit in it. When the institute **is** QAU, the QAU logo is shown
  **once** (K2): the row shows CDA + HEC only, still centred.
- **Institute logo**: no longer beside the photo. It sits in the band, inside a **white rounded chip** (8 × 8 mm, 0.5 mm
  padding) to the left of the short name. The white chip keeps the logo legible even though the band colour is
  usually taken from that same logo. The chip + short name are centred together; a long short name shrinks to fit
  before the chip is dropped.
- The institute logo also stays on the back (small, near the lost-and-found address, §4).

**Vertical budget (front, 85.6 mm)** — for the template and the overflow check (§7.5):

| Block | Height |
|---|---|
| Top safe margin | 3 mm |
| Event logos strip | 7 mm |
| Header (title + date) | 9 mm |
| Gap | 2 mm |
| Photo (centred) | 32.5 mm |
| Gap | 1.5 mm |
| Name (≤ 2 lines) + programme | 10 mm |
| Band (logo chip + short name) | 9 mm |
| Category tag + code | 4 mm |
| Day boxes | 4 mm |
| Bottom safe margin | 3.6 mm |
| **Total** | **85.6 mm** |

If the name takes 2 lines at the smallest size and still overflows, the card fails the overflow check rather than
shrinking the photo.

## 4. Back
```
┌───────────────────────────┐
│ GREENING THE CAPITAL      │  thin bar in institute colour
│      ┌───────────┐        │
│      │  QR CODE  │        │  ≥ 25 mm, black on white, no personal data
│      └───────────┘        │
│    GTC27-QAU-00041-K      │
│ • Wear at all times in    │
│   the exhibition area     │
│ • Non-transferable        │
│ • Show CNIC if asked      │
│ Verify: <domain>/verify   │
│ IF FOUND, PLEASE RETURN TO│
│ Dept. of Plant Sciences,  │  institute lost & found address (≤ 3 lines)
│ Quaid-i-Azam University,  │
│ Islamabad · 051-XXXXXXX   │
│ [institute logo, small]   │
└───────────────────────────┘
```

## 5. Colour rules
- Colour picked per INSTITUTES_AND_FOCAL_PERSONS.md §6 (logo-based suggestion, contrast ≥ 4.5:1 for white text, ΔE warning vs other institutes, admin confirms).
- QR always black on white (never tinted).
- Light colours (e.g. yellow logos): band text switches to near-black automatically if contrast with white fails.
- Printing on office printers shifts colours — the dashboard shows a note: "colours may look slightly different on your printer".

## 6. Photo rules
Recent, front-facing, head and shoulders, plain light background, no sunglasses/caps (religious head coverings fine if face visible),
no filters/group photos, ≥ 600 × 750 px. Server checks one face, face size, blur, brightness.

## 7. Print layouts (institute dashboard + admin console)

### 7.1 A4, 9 cards per sheet (main option)
- 3 columns × 3 rows of 54 × 85.6 mm cards → 162 × 256.8 mm, centred on A4 (margins 24 mm sides, ~20 mm top/bottom), 0 mm gutters with shared crop marks — or 3 mm gutters if cutting by scissors (setting).
- **Page 1 = fronts, page 2 = backs**, repeated per 9 cards.
- Backs are **mirrored left↔right** so that after **duplex long-edge** printing each back lands behind its front.
- Variants: duplex PDF; fronts-only PDF + backs-only PDF (manual feed); **alignment test page** (crosshairs at card corners on both sides).
- Recommended stock: 250–300 gsm matte card, or print on 120 gsm paper and place in badge holder (cheaper, works fine).
- Last sheet may be partial; empty slots left blank.

### 7.2 Single CR80 (PVC card printers)
One card per 2 pages (front, back), 54 × 85.6 mm page size, optional 2 mm bleed.

### 7.3 PNG ZIP and JPEG ZIP
`0001_GTC27-QAU-00041-K_front.png`, `…_back.png`, 300 DPI. Same as JPEG (`jpeg_zip`, quality 95, no chroma
subsampling so the QR stays crisp): `0001_GTC27-QAU-00041-K_front.jpg`, `…_back.jpg`.

### 7.3a One student's card as JPEG
Every approved registration gets its card (signed QR + frozen theme) **at approval**; images are rendered on first
use and cached per version. The focal person (own institute) and admins (any institute) can download one student's
card at any time: `GTC27-QAU-00041-K_Ali_Raza_front.jpg` / `_back.jpg`, or both in one ZIP. A download counts as
printing (sets "printed", so the card can be handed over) and is audit-logged; the on-screen preview does not.

### 7.4 Print job options
New since last print (default) · all approved · selected · re-issued only. Sort by name or department/programme.
Each job is logged; re-issued cards carry a small "v2" marker next to the code so old and new can be told apart.

### 7.5 Quality checks before a file is offered
- Every card's QR is decoded back from the rendered image (automated).
- Name/designation overflow → error shown to the focal person with "set a shorter card name".
- Photo status must be `ok`.

## 8. Paper entry slip
The only exception to hard cards: pre-printed A6 slips on coloured paper, bound at the help desk — layout in DESK_OPERATIONS.md §2.
Admin generates the blank-slip PDF (4 per A4) from the admin console.

## 8a. No digital card
Card files are available only in the focal dashboard (and admin console). Students get an approval email telling them to collect the printed card from their focal person. Phone screenshots are not accepted at the gate (K3).

## 9. Implementation
- Templates: `apps/api/app/templates/card_front.html`, `card_back.html` (CSS variables for theme colour; Jinja-style
  placeholders). Preview for design work: `app.scripts.render_card_preview`.
- Issue (`services/cards.py`): the first time an approved registration needs a card (preview, print, roster) a `card`
  row is created with the signed QR and a frozen `theme_snapshot` (institute colour, logo, address, phone, name,
  programme, days). Re-issue = new version; the old one is superseded.
- Render (`services/card_render.py`): headless Chrome screenshots at 300 DPI (638 × 1011 px). Name fitting: one line
  12 → 9.5 pt, else two lines 9 → 8 pt, else "set a shorter card name". Every back's QR is decoded (zxing-cpp) and
  must equal the token before the card can be used. PNGs are cached per card version.
- Print files (`services/print_layouts.py`): composed with Pillow at 300 DPI into PDF/ZIP (no WeasyPrint needed);
  geometry tests in `tests/test_print_layouts.py`.
- Event logos (CDA, HEC, QAU) are loaded into storage with `app.scripts.load_event_logos --dir …` (official files,
  not in git). Colour extraction: `services/institute_colour.py`.
