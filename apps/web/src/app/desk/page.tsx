"use client";
// Event-day help desk (DESK_OPERATIONS.md): find people, record desk hand-over, bind paper entry slips, and enter
// walk-ins for admin approval. Runs online over mobile data.
import { useCallback, useEffect, useState } from "react";
import { api, ApiError, imageUrl, tokens, upload } from "@/lib/client";
import { EVENT_DAYS, REG_STATUS_LABEL, type DeskRow } from "@/lib/types";
import { Button, ErrorBox, Field, inputCls } from "@/components/ui";
import { QrScanner } from "@/components/qr-scanner";
import { emptyStudentForm, StudentForm, toPayload } from "@/components/student";

const auth = { desk: true };
type Inst = { id: string; short_name: string; name: string };

function todayEventDay(): number {
  const d = new Date().toLocaleDateString("en-CA", { timeZone: "Asia/Karachi" });
  return { "2027-01-19": 1, "2027-01-20": 2, "2027-01-21": 3 }[d] ?? 1;
}

export default function DeskPage() {
  const [state, setState] = useState<"loading" | "signin" | "ready">("loading");
  const [insts, setInsts] = useState<Inst[]>([]);
  useEffect(() => {
    api<Inst[]>("/desk/institutes", { auth })
      .then((x) => {
        setInsts(x);
        setState("ready");
      })
      .catch(() => {
        tokens.setDesk(null);
        setState("signin");
      });
  }, []);
  if (state === "loading") return <main className="p-10">Loading…</main>;
  if (state === "signin")
    return (
      <DeskLogin
        onDone={async () => {
          setInsts(await api<Inst[]>("/desk/institutes", { auth }));
          setState("ready");
        }}
      />
    );
  return <Desk insts={insts} onSignOut={() => (tokens.setDesk(null), setState("signin"))} />;
}

function DeskLogin({ onDone }: { onDone: () => Promise<void> }) {
  const [u, setU] = useState("");
  const [p, setP] = useState("");
  const [error, setError] = useState<string | null>(null);
  return (
    <main className="mx-auto flex w-full max-w-sm flex-1 flex-col gap-4 px-6 py-16">
      <h1 className="text-2xl font-semibold">Help desk sign in</h1>
      <ErrorBox message={error} />
      <form
        className="flex flex-col gap-4"
        onSubmit={async (e) => {
          e.preventDefault();
          setError(null);
          try {
            const r = await api<{ access_token: string }>("/auth/staff/login", { body: { username: u, password: p } });
            tokens.setDesk(r.access_token);
            await onDone();
          } catch (err) {
            tokens.setDesk(null);
            setError(err instanceof ApiError ? err.message : "Sign in failed.");
          }
        }}
      >
        <Field label="Username">
          <input className={inputCls} autoComplete="username" value={u} onChange={(e) => setU(e.target.value)} />
        </Field>
        <Field label="Password">
          <input className={inputCls} type="password" autoComplete="current-password" value={p} onChange={(e) => setP(e.target.value)} />
        </Field>
        <Button>Sign in</Button>
      </form>
    </main>
  );
}

function Desk({ insts, onSignOut }: { insts: Inst[]; onSignOut: () => void }) {
  const [tab, setTab] = useState<"lookup" | "walkin">("lookup");
  const [q, setQ] = useState("");
  const [rows, setRows] = useState<DeskRow[] | null>(null);
  const [sel, setSel] = useState<DeskRow | null>(null);
  const [scan, setScan] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const search = useCallback(async (query: string) => {
    setError(null);
    setSel(null);
    try {
      const r = await api<DeskRow[]>(`/desk/lookup?q=${encodeURIComponent(query)}`, { auth });
      setRows(r);
      if (r.length === 1) setSel(r[0]);
      setScan(false);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Lookup failed. Is mobile data on?");
    }
  }, []);

  return (
    <main className="mx-auto flex w-full max-w-5xl flex-1 flex-col gap-4 px-4 py-6">
      <header className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold">Help desk</h1>
        <button className="text-sm underline" onClick={onSignOut}>
          Sign out
        </button>
      </header>
      <nav className="flex gap-1 border-b">
        {(["lookup", "walkin"] as const).map((t) => (
          <button key={t} onClick={() => setTab(t)} className={`-mb-px border-b-2 px-3 py-2 text-sm ${tab === t ? "border-green-800 font-semibold" : "border-transparent"}`}>
            {t === "lookup" ? "Find a person" : "Walk-in"}
          </button>
        ))}
      </nav>
      <ErrorBox message={error} />
      {tab === "lookup" ? (
        <>
          <form
            className="flex flex-wrap gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              if (q.trim()) search(q.trim());
            }}
          >
            <input className={`${inputCls} min-w-64 flex-1`} placeholder="CNIC / B-Form, card code, enrollment no. or name" value={q} onChange={(e) => setQ(e.target.value)} />
            <Button>Search</Button>
            <Button type="button" variant="secondary" onClick={() => setScan(!scan)}>
              {scan ? "Stop camera" : "Scan card"}
            </Button>
          </form>
          {scan && <QrScanner onScan={(t) => search(t)} />}
          <div className="grid gap-4 md:grid-cols-[1fr_1.2fr]">
            <ul className="divide-y rounded-lg border">
              {rows?.length === 0 && <li className="p-4 text-sm text-neutral-500">No one found. For someone not registered, use Walk-in.</li>}
              {rows?.map((r) => (
                <li key={r.id}>
                  <button className={`w-full p-3 text-left text-sm ${sel?.id === r.id ? "bg-green-50" : ""}`} onClick={() => setSel(r)}>
                    <span className="font-medium">{r.full_name}</span> · {r.institute}
                    <span className="block text-xs text-neutral-500">
                      {REG_STATUS_LABEL[r.status]} · {r.attendee_code ?? "no code"} · {r.id_masked}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
            {sel && <Person key={sel.id} r={sel} onChange={(x) => setSel(x)} />}
          </div>
        </>
      ) : (
        <WalkIn insts={insts} onCreated={(name) => (setTab("lookup"), setQ(name), search(name))} />
      )}
    </main>
  );
}

function Person({ r, onChange }: { r: DeskRow; onChange: (r: DeskRow) => void }) {
  const [photo, setPhoto] = useState<string | null>(null);
  const [binding, setBinding] = useState(false);
  const [serial, setSerial] = useState("");
  const [days, setDays] = useState<number[]>([todayEventDay()]);
  const [reason, setReason] = useState("lost_card");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  useEffect(() => {
    let u: string | null = null;
    if (r.has_photo)
      imageUrl(`/desk/registrations/${r.id}/photo.jpg`, auth)
        .then((x) => {
          u = x;
          setPhoto(x);
        })
        .catch(() => {});
    return () => {
      if (u) URL.revokeObjectURL(u);
    };
  }, [r.id, r.has_photo]);

  async function bind(body: { slip_token?: string; serial?: string }) {
    setError(null);
    try {
      const out = await api<DeskRow & { bound_serial: string }>("/desk/slips/bind", { auth, body: { ...body, registration_id: r.id, days, reason } });
      setBinding(false);
      setNotice(`Slip ${out.bound_serial} bound. Write the name, institute and CNIC last 4 on it, tick the day, sign.`);
      onChange(out);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not bind.");
    }
  }

  return (
    <section className="flex flex-col gap-3 rounded-lg border p-4 text-sm">
      <div className="flex gap-3">
        <div className="aspect-[4/5] w-28 shrink-0 overflow-hidden rounded bg-neutral-200">
          {photo && (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={photo} alt={`Photo of ${r.full_name}`} className="h-full w-full object-cover" />
          )}
        </div>
        <div className="flex flex-col gap-0.5">
          <span className="text-base font-semibold">{r.full_name}</span>
          <span>{r.institute_name}</span>
          <span>{r.status_label}</span>
          <span className="font-mono text-xs">{r.attendee_code}</span>
        </div>
      </div>
      <dl className="grid grid-cols-[8rem_1fr] gap-x-3 gap-y-1">
        <dt className="text-neutral-500">CNIC/B-Form</dt>
        <dd className="font-mono">{r.id_masked} (check the physical card)</dd>
        <dt className="text-neutral-500">Enrollment</dt>
        <dd>{r.enrollment_no ?? "—"}</dd>
        <dt className="text-neutral-500">Card</dt>
        <dd>
          {r.card_version ? `v${r.card_version}` : "not issued"} · {r.printed ? "printed" : "not printed"} ·{" "}
          {r.handed_over_at ? `handed over (${r.handed_over_method})` : "not handed over"}
        </dd>
        <dt className="text-neutral-500">Slip</dt>
        <dd>{r.slip ? `${r.slip.serial} (${r.slip.reason})` : "none"}</dd>
        <dt className="text-neutral-500">Focal person</dt>
        <dd>
          {r.focal_person.name}{" "}
          {r.focal_person.phone && (
            <a className="text-green-800 underline" href={`tel:${r.focal_person.phone}`}>
              {r.focal_person.phone}
            </a>
          )}
        </dd>
      </dl>
      <ErrorBox message={error} />
      {notice && <p className="rounded border border-green-200 bg-green-50 px-3 py-2 text-green-900">{notice}</p>}
      {r.status === "approved" && (
        <div className="flex flex-wrap gap-2">
          {!r.handed_over_at && r.printed && (
            <Button
              onClick={async () => {
                try {
                  onChange(await api<DeskRow>(`/desk/handovers/${r.id}`, { auth, method: "POST" }));
                  setNotice("Hand-over recorded.");
                } catch (e) {
                  setError(e instanceof ApiError ? e.message : "Failed.");
                }
              }}
            >
              Record hand-over (CNIC checked)
            </Button>
          )}
          <Button variant="secondary" onClick={() => setBinding(!binding)}>
            {binding ? "Cancel slip" : "Issue paper slip"}
          </Button>
        </div>
      )}
      {r.status !== "approved" && (
        <p className="text-amber-800">Not approved: a slip can only be issued once approved (walk-ins by an admin).</p>
      )}
      {binding && (
        <div className="flex flex-col gap-3 rounded border p-3">
          <div className="flex flex-wrap gap-4">
            <label className="flex flex-col gap-1">
              <span className="font-medium">Reason</span>
              <select className={inputCls} value={reason} onChange={(e) => setReason(e.target.value)}>
                <option value="lost_card">Lost card (ask an admin to re-issue the card first, so the lost one stops working)</option>
                <option value="correction">Wrong details on card</option>
                <option value="walk_in">Walk-in</option>
              </select>
            </label>
            <fieldset className="flex flex-col gap-1">
              <legend className="font-medium">Valid on</legend>
              <div className="flex gap-3">
                {EVENT_DAYS.map((d) => (
                  <label key={d.n} className="flex items-center gap-1">
                    <input type="checkbox" checked={days.includes(d.n)} onChange={(e) => setDays(e.target.checked ? [...days, d.n].sort() : days.filter((x) => x !== d.n))} />
                    {d.label}
                  </label>
                ))}
              </div>
            </fieldset>
          </div>
          <p>Scan the blank slip&apos;s QR, or type its serial:</p>
          <QrScanner onScan={(t) => t.startsWith("GTS1.") && bind({ slip_token: t })} />
          <form
            className="flex gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              if (serial.trim()) bind({ serial: serial.trim() });
            }}
          >
            <input className={`${inputCls} w-32 font-mono uppercase`} placeholder="S-0142" value={serial} onChange={(e) => setSerial(e.target.value)} />
            <Button disabled={days.length === 0}>Bind slip</Button>
          </form>
        </div>
      )}
    </section>
  );
}

function WalkIn({ insts, onCreated }: { insts: Inst[]; onCreated: (name: string) => void }) {
  const [inst, setInst] = useState("");
  const [email, setEmail] = useState("");
  const [created, setCreated] = useState<DeskRow | null>(null);
  const [files, setFiles] = useState<{ photo?: boolean; card?: boolean }>({});
  const [error, setError] = useState<string | null>(null);

  if (created)
    return (
      <section className="flex flex-col gap-3 text-sm">
        <p className="rounded border border-green-200 bg-green-50 px-3 py-2 text-green-900">
          {created.full_name} saved. Take their photo and a photo of their student ID card, then ask an admin to approve.
        </p>
        <ErrorBox message={error} />
        {(["photo", "card"] as const).map((k) => (
          <label key={k} className="flex items-center gap-2">
            <span className="w-40 font-medium">{k === "photo" ? "Photo" : "Student ID card"}</span>
            <input
              type="file"
              accept="image/jpeg,image/png"
              capture={k === "photo" ? "user" : "environment"}
              onChange={async (e) => {
                const f = e.target.files?.[0];
                if (!f) return;
                try {
                  await upload(`/desk/walk-ins/${created.id}/${k === "photo" ? "photo" : "student-card"}`, f, auth);
                  setFiles((x) => ({ ...x, [k]: true }));
                } catch (err) {
                  setError(err instanceof ApiError ? err.message : "Upload failed.");
                }
              }}
            />
            {files[k] && <span className="text-green-800">✓</span>}
          </label>
        ))}
        <Button className="w-fit" onClick={() => onCreated(created.full_name)}>
          Done: find them in the list
        </Button>
      </section>
    );

  return (
    <section className="flex max-w-2xl flex-col gap-4">
      <p className="text-sm text-neutral-600">
        Students of an approved institute only. Check their CNIC/B-Form and student ID card physically. An admin approves
        (seat rules apply), then issue a paper slip.
      </p>
      <ErrorBox message={error} />
      <div className="grid gap-4 sm:grid-cols-2">
        <Field label="Institute">
          <select className={inputCls} required value={inst} onChange={(e) => setInst(e.target.value)}>
            <option value="">Choose…</option>
            {insts.map((i) => (
              <option key={i.id} value={i.id}>
                {i.short_name}: {i.name}
              </option>
            ))}
          </select>
        </Field>
        <Field label="Email">
          <input className={inputCls} type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
        </Field>
      </div>
      <StudentForm
        initial={{ ...emptyStudentForm, days: [todayEventDay()] }}
        editing={false}
        submitLabel="Save walk-in"
        onSubmit={async (f) => {
          if (!inst || !email) throw new ApiError(422, "VALIDATION", "Choose the institute and enter the email.");
          setCreated(await api<DeskRow>("/desk/walk-ins", { auth, body: { ...toPayload(f), event_institute_id: inst, email } }));
        }}
      />
    </section>
  );
}
