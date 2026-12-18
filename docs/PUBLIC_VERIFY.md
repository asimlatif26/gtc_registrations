# PUBLIC_VERIFY.md — Public "verify a card" page

Required (DECISIONS C7). `https://<domain>/verify`.

## 1. Purpose
Anyone can check that a card is genuine and currently valid, without an app and without learning who the holder is.

## 2. Input
1. Scan the QR in the browser (signature checked in the browser with the public key, then status from server), or
2. Type the attendee code (check character validated first).

## 3. Output
| Result | Shown |
|---|---|
| ✅ Valid | "Valid card — Greening the Capital Conference 2027", **institute name + logo**, category, valid days |
| ⚠️ Replaced | "This card has been replaced by a newer one" |
| ❌ Revoked / institute suspended | "This card is not valid" |
| ❌ Not found / forged | "Not a valid Greening the Capital card" |

Institute is shown because it's already printed on the card and helps someone return a found card to the right place.
**Never shown:** name, photo, CNIC, phone, email, programme, entry or hand-over history.

## 4. Abuse protection
Rate limit 20/IP/hour, CAPTCHA after 5; check character on codes; same-shaped responses for not-found vs revoked; no search or listing; requests logged without personal data.

## 5. API
`POST /public/verify` `{token}|{code}` → `{result, event, institute?, category, days}`; `GET /public/keys`.
