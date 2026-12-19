"use client";
// Focal person dashboard (docs/INSTITUTES_AND_FOCAL_PERSONS.md §5): seats, registration link, and the student
// queue: review the ID card, approve within seats, waitlist, request changes, reject, revoke.
// Everything is scoped server-side to the signed-in focal person's institute.
import { useRouter } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { api, ApiError, download, imageUrl, tokens } from "@/lib/client";
import {
  EVENT_DAYS,
  REG_STATUS_LABEL,
  type FocalDetail,
  type FocalOverview,
  type FocalRow,
  type RegistrationStatus,
} from "@/lib/types";
import Link from "next/link";
import { Button, ErrorBox } from "@/components/ui";
import { SeatRequestBox } from "@/components/seat-request";

const auth = { focal: true };

const TABS: { status: RegistrationStatus; label: string }[] = [
  { status: "submitted", label: "Pending" },
  { status: "waitlisted", label: "Waitlist" },
  { status: "changes_requested", label: "Changes requested" },
  { status: "approved", label: "Approved" },
  { status: "rejected", label: "Not approved" },
  { status: "revoked", label: "Cancelled" },
  { status: "withdrawn", label: "Withdrawn" },
];

export default function InstituteDashboardPage() {
  return (
    <Suspense fallback={<main className="p-10">Loading…</main>}>
      <Dashboard />
    </Suspense>
  );
}

function Dashboard() {
  const router = useRouter();
  const [ov, setOv] = useState<FocalOverview | null>(null);
  const [tab, setTab] = useState<RegistrationStatus>("submitted");
  const [rows, setRows] = useState<FocalRow[]>([]);
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [openId, setOpenId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  const refresh = useCallback(() => setVersion((v) => v + 1), []);

  useEffect(() => {
    const fail = (e: unknown) => {
      if (e instanceof ApiError && (e.status === 401 || e.status === 403)) {
        tokens.setFocal(null);
        router.replace("/institute/login");
      } else setError(e instanceof Error ? e.message : "Could not load.");
    };
    api<FocalOverview>("/focal/overview", { auth }).then(setOv).catch(fail);
    api<FocalRow[]>(`/focal/registrations?status=${tab}`, { auth })
      .then((r) => {
        setRows(r);
        setSelected(new Set());
      })
      .catch(fail);
  }, [tab, version, router]);

  async function bulkApprove() {
    setError(null);
    try {
      const r = await api<{ approved: string[]; skipped: { id: string; reason: string }[]; seats_left: number }>(
        "/focal/registrations/bulk-approve",
        { auth, body: { ids: [...selected] } },
      );
      const noSeat = r.skipped.filter((s) => s.reason === "no_seats_left").length;
      setNotice(
        `Approved ${r.approved.length}.` +
          (noSeat ? ` ${noSeat} not approved because all seats are used; waitlist them or request more seats.` : ""),
      );
      refresh();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Bulk approve failed.");
    }
  }

  if (!ov) return <main className="p-10">{error ? <ErrorBox message={error} /> : "Loading…"}</main>;
  const pct = ov.seat_quota ? Math.min(100, Math.round((ov.seats_used / ov.seat_quota) * 100)) : 0;
  const reviewable = tab === "submitted" || tab === "waitlisted";

  return (
    <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-6 px-4 py-8 sm:px-6">
      <header className="flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <span className="h-10 w-2 rounded" style={{ background: ov.institute.colour_hex ?? "#1F5F3A" }} />
          <div>
            <h1 className="text-2xl font-semibold">{ov.institute.short_name} dashboard</h1>
            <p className="text-sm text-neutral-600">{ov.institute.name}</p>
          </div>
        </div>
        <nav className="flex flex-wrap items-center gap-2 text-sm">
          <Link className="rounded border bg-green-800 px-3 py-2 text-white hover:bg-green-900" href="/institute/print">
            Print cards
          </Link>
          <Link className="rounded border px-3 py-2 hover:bg-neutral-50" href="/institute/handover">
            Hand-over
          </Link>
          <Link className="rounded border px-3 py-2 hover:bg-neutral-50" href="/institute/poster">
            Poster
          </Link>
          <Link className="rounded border px-3 py-2 hover:bg-neutral-50" href="/institute/profile">
            Institute profile
          </Link>
          <Button variant="secondary" onClick={() => download("/focal/exports/students.xlsx", auth, "students.xlsx").catch(() => setError("Export failed."))}>
            Export students
          </Button>
          <Button
            variant="secondary"
            onClick={() => {
              tokens.setFocal(null);
              router.replace("/institute/login");
            }}
          >
            Sign out
          </Button>
        </nav>
      </header>

      <section className="grid gap-4 md:grid-cols-[1fr_1.4fr]">
        <div className="flex flex-col gap-2 rounded-lg border p-4">
          <div className="flex items-baseline justify-between">
            <span className="text-sm font-medium">Seats</span>
            <span className="text-2xl font-semibold tabular-nums">
              {ov.seats_used} <span className="text-base text-neutral-500">/ {ov.seat_quota} used</span>
            </span>
          </div>
          <div className="h-2 overflow-hidden rounded bg-neutral-200" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100} aria-label="Seats used">
            <div className={`h-full ${pct >= 100 ? "bg-red-700" : "bg-green-800"}`} style={{ width: `${pct}%` }} />
          </div>
          <p className="text-sm text-neutral-600">
            {ov.seats_left} left · {ov.counts.submitted} pending · {ov.counts.waitlisted} waitlisted
          </p>
          <SeatRequestBox onChange={refresh} />
          {ov.approval_closes_at && (
            <p className="text-xs text-neutral-500">
              Approvals close {new Date(ov.approval_closes_at).toLocaleString("en-GB", { timeZone: "Asia/Karachi", dateStyle: "medium", timeStyle: "short" })} (PKT)
            </p>
          )}
        </div>
        <JoinLinkBox ov={ov} onRotated={refresh} />
      </section>

      <ErrorBox message={error} />
      {notice && <p className="rounded border border-green-200 bg-green-50 px-3 py-2 text-sm text-green-900">{notice}</p>}

      <nav className="flex flex-wrap gap-1 border-b" aria-label="Registration status">
        {TABS.map((t) => (
          <button
            key={t.status}
            onClick={() => {
              setTab(t.status);
              setOpenId(null);
              setNotice(null);
            }}
            className={`-mb-px border-b-2 px-3 py-2 text-sm ${tab === t.status ? "border-green-800 font-semibold" : "border-transparent text-neutral-600 hover:text-black"}`}
          >
            {t.label} <span className="tabular-nums text-neutral-500">{ov.counts[t.status]}</span>
          </button>
        ))}
      </nav>

      {tab === "submitted" && rows.length > 0 && (
        <div className="flex flex-wrap items-center gap-3 text-sm">
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={selected.size === rows.length}
              onChange={(e) => setSelected(e.target.checked ? new Set(rows.map((r) => r.id)) : new Set())}
            />
            Select all
          </label>
          <Button disabled={selected.size === 0} onClick={bulkApprove}>
            Approve selected ({selected.size})
          </Button>
          {selected.size > ov.seats_left && (
            <span className="text-amber-800">Only {ov.seats_left} seats left; the rest stay pending.</span>
          )}
        </div>
      )}

      <div className="grid gap-4 lg:grid-cols-[1fr_26rem]">
        <ul className="flex flex-col divide-y rounded-lg border">
          {rows.length === 0 && <li className="p-6 text-sm text-neutral-500">Nobody here.</li>}
          {rows.map((r) => (
            <li key={r.id} className={`flex items-center gap-3 p-3 ${openId === r.id ? "bg-green-50" : ""}`}>
              {tab === "submitted" && (
                <input
                  type="checkbox"
                  aria-label={`Select ${r.full_name}`}
                  checked={selected.has(r.id)}
                  onChange={(e) => {
                    const s = new Set(selected);
                    if (e.target.checked) s.add(r.id);
                    else s.delete(r.id);
                    setSelected(s);
                  }}
                />
              )}
              <Thumb id={r.id} has={r.has_photo} />
              <button className="flex flex-1 flex-col items-start text-left" onClick={() => setOpenId(r.id)}>
                <span className="font-medium">{r.full_name}</span>
                <span className="text-xs text-neutral-600">
                  {r.enrollment_no} · {r.programme}, sem {r.semester}
                </span>
                <span className="text-xs text-neutral-500">
                  {r.email}{" "}
                  {r.institutional_email_verified ? (
                    <span className="rounded bg-green-100 px-1 text-green-900">institutional</span>
                  ) : (
                    <span className="rounded bg-amber-100 px-1 text-amber-900">personal email</span>
                  )}
                </span>
              </button>
              {r.attendee_code && <span className="hidden font-mono text-xs sm:inline">{r.attendee_code}</span>}
            </li>
          ))}
        </ul>
        {openId ? (
          <DetailPanel
            key={openId}
            id={openId}
            reviewable={reviewable}
            seatsLeft={ov.seats_left}
            onDone={(msg) => {
              setNotice(msg);
              setOpenId(null);
              refresh();
            }}
          />
        ) : (
          <p className="hidden rounded-lg border border-dashed p-6 text-sm text-neutral-500 lg:block">
            Select a student to see their photo and student ID card.
          </p>
        )}
      </div>
    </main>
  );
}

function JoinLinkBox({ ov, onRotated }: { ov: FocalOverview; onRotated: () => void }) {
  const [copied, setCopied] = useState(false);
  const [error, setError] = useState<string | null>(null);
  return (
    <div className="flex flex-col gap-2 rounded-lg border p-4">
      <span className="text-sm font-medium">Registration link for your students</span>
      <div className="flex flex-wrap items-center gap-2">
        <code className="break-all rounded bg-neutral-100 px-2 py-1 text-sm">{ov.join_link}</code>
        <Button
          variant="secondary"
          onClick={async () => {
            await navigator.clipboard.writeText(ov.join_link ?? "");
            setCopied(true);
            setTimeout(() => setCopied(false), 2000);
          }}
        >
          {copied ? "Copied" : "Copy"}
        </Button>
      </div>
      <p className="text-xs text-neutral-600">
        Join code <b className="font-mono">{ov.join_code}</b>. Students can use any email; those at{" "}
        {ov.email_domains.join(", ") || "your domains"} are marked institutional.
      </p>
      <ErrorBox message={error} />
      <button
        className="w-fit text-xs text-red-800 underline"
        onClick={async () => {
          if (!window.confirm("Make a new link? The current link stops working immediately; students already registered are not affected.")) return;
          try {
            await api("/focal/join-code/rotate", { auth, method: "POST" });
            onRotated();
          } catch (e) {
            setError(e instanceof ApiError ? e.message : "Could not change the link.");
          }
        }}
      >
        Link shared too widely? Make a new one
      </button>
    </div>
  );
}

function Thumb({ id, has }: { id: string; has: boolean }) {
  const [url, setUrl] = useState<string | null>(null);
  useEffect(() => {
    if (!has) return;
    let u: string | null = null;
    let live = true;
    imageUrl(`/focal/registrations/${id}/photo.jpg?thumb=true`, auth)
      .then((x) => {
        u = x;
        if (live) setUrl(x);
      })
      .catch(() => {});
    return () => {
      live = false;
      if (u) URL.revokeObjectURL(u);
    };
  }, [id, has]);
  return (
    <div className="h-12 w-10 shrink-0 overflow-hidden rounded bg-neutral-200">
      {url && (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={url} alt="" className="h-full w-full object-cover" />
      )}
    </div>
  );
}

function DetailPanel({
  id,
  reviewable,
  seatsLeft,
  onDone,
}: {
  id: string;
  reviewable: boolean;
  seatsLeft: number;
  onDone: (msg: string) => void;
}) {
  const [d, setD] = useState<FocalDetail | null>(null);
  const [photo, setPhoto] = useState<string | null>(null);
  const [card, setCard] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const [mode, setMode] = useState<null | "reject" | "request-changes" | "revoke" | "reissue-request">(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const urls: string[] = [];
    api<FocalDetail>(`/focal/registrations/${id}`, { auth })
      .then(async (x) => {
        setD(x);
        if (x.has_photo) {
          const u = await imageUrl(`/focal/registrations/${id}/photo.jpg`, auth);
          urls.push(u);
          setPhoto(u);
        }
        if (x.has_student_card) {
          const u = await imageUrl(`/focal/registrations/${id}/student-card`, auth);
          urls.push(u);
          setCard(u);
        }
      })
      .catch((e) => setError(e instanceof ApiError ? e.message : "Could not load."));
    return () => urls.forEach((u) => URL.revokeObjectURL(u));
  }, [id]);

  async function act(action: string, body?: unknown, msg?: string) {
    setError(null);
    setBusy(true);
    try {
      await api(`/focal/registrations/${id}/${action}`, { auth, method: "POST", body });
      onDone(msg ?? "Done.");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  }

  if (!d) return <aside className="rounded-lg border p-4 text-sm">{error ? <ErrorBox message={error} /> : "Loading…"}</aside>;
  return (
    <aside className="flex flex-col gap-4 rounded-lg border p-4 lg:sticky lg:top-4 lg:self-start">
      <div className="flex gap-3">
        <div className="aspect-[4/5] w-28 shrink-0 overflow-hidden rounded bg-neutral-200">
          {photo && (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={photo} alt={`Photo of ${d.full_name}`} className="h-full w-full object-cover" />
          )}
        </div>
        <div className="flex flex-col gap-0.5 text-sm">
          <span className="text-base font-semibold">
            {d.title ? `${d.title} ` : ""}
            {d.full_name}
          </span>
          <span>{REG_STATUS_LABEL[d.status]}</span>
          {d.attendee_code && <span className="font-mono text-xs">{d.attendee_code}</span>}
          <span className="text-xs text-neutral-600">{d.email}</span>
        </div>
      </div>
      <dl className="grid grid-cols-[8rem_1fr] gap-x-3 gap-y-1 text-sm">
        <dt className="text-neutral-500">Enrollment no.</dt>
        <dd className="font-medium">{d.enrollment_no}</dd>
        <dt className="text-neutral-500">Studies</dt>
        <dd>
          {d.programme}, {d.department}, sem {d.semester}
        </dd>
        <dt className="text-neutral-500">{d.id_type === "passport" ? "Passport" : d.id_type === "bform" ? "B-Form" : "CNIC"}</dt>
        <dd className="font-mono">{d.id_masked}</dd>
        <dt className="text-neutral-500">Mobile</dt>
        <dd className="font-mono">••• {d.mobile_last4}</dd>
        <dt className="text-neutral-500">Days</dt>
        <dd>{EVENT_DAYS.filter((x) => d.days.includes(x.n)).map((x) => x.label).join(", ")}</dd>
        {d.review_note && (
          <>
            <dt className="text-neutral-500">Note</dt>
            <dd>{d.review_note}</dd>
          </>
        )}
      </dl>
      <div className="flex flex-col gap-1">
        <span className="text-sm font-medium">Student ID card</span>
        {card ? (
          <a href={card} target="_blank" rel="noreferrer" title="Open full size">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={card} alt={`Student ID card of ${d.full_name}`} className="w-full rounded border" />
          </a>
        ) : (
          <span className="text-sm text-neutral-500">Not uploaded</span>
        )}
        <span className="text-xs text-neutral-500">Check the name, photo and enrollment number match. Click to enlarge.</span>
      </div>

      {d.status === "approved" && <CardPreview id={id} />}
      {d.status === "approved" && d.category === "ST" && (
        <p className="text-sm">
          {d.handed_over_at
            ? `Card handed over ${new Date(d.handed_over_at).toLocaleDateString("en-GB", { timeZone: "Asia/Karachi" })}.`
            : "Card not handed over yet."}
        </p>
      )}
      <ErrorBox message={error} />
      {mode ? (
        <form
          className="flex flex-col gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            act(
              mode,
              { reason },
              {
                reject: "Rejected.",
                "request-changes": "Changes requested.",
                revoke: "Approval cancelled; the seat is free.",
                "reissue-request": "Sent to the organizers. You'll get an email when the new card is ready to print.",
              }[mode],
            );
          }}
        >
          <label className="flex flex-col gap-1 text-sm">
            <span className="font-medium">
              {mode === "request-changes"
                ? "What should the student change?"
                : mode === "reissue-request"
                  ? "What is wrong on the card? (the organizers re-issue it)"
                  : "Reason (the student sees this)"}
            </span>
            <textarea className="rounded border px-2 py-1" rows={3} required minLength={3} value={reason} onChange={(e) => setReason(e.target.value)} />
          </label>
          <div className="flex gap-2">
            <Button variant={mode === "request-changes" || mode === "reissue-request" ? "primary" : "danger"} disabled={busy}>
              {mode === "request-changes" || mode === "reissue-request" ? "Send request" : mode === "reject" ? "Reject" : "Cancel approval"}
            </Button>
            <Button type="button" variant="secondary" onClick={() => setMode(null)}>
              Back
            </Button>
          </div>
        </form>
      ) : (
        <div className="flex flex-wrap gap-2">
          {reviewable && (
            <Button disabled={busy || seatsLeft <= 0} onClick={() => act("approve", undefined, `${d.full_name} approved.`)}>
              Approve
            </Button>
          )}
          {d.status === "submitted" && (
            <Button variant="secondary" disabled={busy} onClick={() => act("waitlist", undefined, `${d.full_name} waitlisted.`)}>
              Waitlist
            </Button>
          )}
          {reviewable && (
            <Button variant="secondary" disabled={busy} onClick={() => setMode("request-changes")}>
              Request changes
            </Button>
          )}
          {(reviewable || d.status === "changes_requested") && (
            <Button variant="danger" disabled={busy} onClick={() => setMode("reject")}>
              Reject
            </Button>
          )}
          {d.status === "approved" && d.category === "ST" && (
            <>
              <Button variant="secondary" disabled={busy} onClick={() => setMode("reissue-request")}>
                Card has wrong details
              </Button>
              <Button variant="danger" disabled={busy} onClick={() => setMode("revoke")}>
                Cancel approval
              </Button>
            </>
          )}
        </div>
      )}
      {reviewable && seatsLeft <= 0 && (
        <p className="text-xs text-amber-800">All seats are used. Waitlist the student, or ask the organizers for more seats.</p>
      )}
    </aside>
  );
}

function CardPreview({ id }: { id: string }) {
  const [urls, setUrls] = useState<{ front: string; back: string } | null>(null);
  const [failed, setFailed] = useState<string | null>(null);
  useEffect(() => {
    const made: string[] = [];
    Promise.all([imageUrl(`/focal/registrations/${id}/card/front.png`, auth), imageUrl(`/focal/registrations/${id}/card/back.png`, auth)])
      .then(([front, back]) => {
        made.push(front, back);
        setUrls({ front, back });
      })
      .catch(() => setFailed("The card preview could not be made. Check the name length and photo."));
    return () => made.forEach((u) => URL.revokeObjectURL(u));
  }, [id]);
  return (
    <div className="flex flex-col gap-1">
      <span className="text-sm font-medium">Card</span>
      {failed ? (
        <span className="text-sm text-red-700">{failed}</span>
      ) : urls ? (
        <>
          <div className="grid grid-cols-2 gap-2">
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={urls.front} alt="Card front" className="w-full rounded border" />
            {/* eslint-disable-next-line @next/next/no-img-element */}
            <img src={urls.back} alt="Card back" className="w-full rounded border" />
          </div>
          <Button
            variant="secondary"
            className="self-start py-1"
            onClick={() =>
              download(`/focal/registrations/${id}/card.zip`, auth, "card.zip").catch(() =>
                setFailed("The card images could not be downloaded."),
              )
            }
          >
            Download card (JPEG)
          </Button>
          <span className="text-xs text-neutral-500">Front and back, 300 DPI. Downloading counts as printing this card.</span>
        </>
      ) : (
        <span className="text-sm text-neutral-500">Preparing preview…</span>
      )}
    </div>
  );
}
