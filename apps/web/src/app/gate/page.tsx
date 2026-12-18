"use client";
// Web gate scanner (VERIFIER_APP.md §1): backup for phones without the Android app. Needs mobile data.
// Scan -> verdict with photo and full details from the server -> Admit / Deny (logged). Supervisors can override.
import { useCallback, useEffect, useState } from "react";
import { api, ApiError, imageUrl, tokens } from "@/lib/client";
import { EVENT_DAYS, type GateCheck } from "@/lib/types";
import { Button, ErrorBox, Field, inputCls } from "@/components/ui";
import { QrScanner } from "@/components/qr-scanner";

const auth = { gate: true };
type Me = { name: string; role: string; supervisor: boolean };

const BANNER = {
  green: "bg-green-700 text-white",
  amber: "bg-amber-400 text-black",
  red: "bg-red-700 text-white",
};

function clientId() {
  return crypto.randomUUID().replace(/-/g, "");
}

export default function GatePage() {
  const [me, setMe] = useState<Me | null | "signin">(null);
  useEffect(() => {
    api<Me>("/verify/me", { auth })
      .then(setMe)
      .catch(() => {
        tokens.setGate(null);
        setMe("signin");
      });
  }, []);
  if (me === null) return <main className="p-10">Loading…</main>;
  if (me === "signin") return <GateLogin onDone={(m) => setMe(m)} />;
  return <Scanner me={me} onSignOut={() => (tokens.setGate(null), setMe("signin"))} />;
}

function GateLogin({ onDone }: { onDone: (m: Me) => void }) {
  const [u, setU] = useState("");
  const [p, setP] = useState("");
  const [error, setError] = useState<string | null>(null);
  return (
    <main className="mx-auto flex w-full max-w-sm flex-1 flex-col gap-4 px-6 py-16">
      <h1 className="text-2xl font-semibold">Gate sign in</h1>
      <ErrorBox message={error} />
      <form
        className="flex flex-col gap-4"
        onSubmit={async (e) => {
          e.preventDefault();
          setError(null);
          try {
            const r = await api<{ access_token: string }>("/auth/staff/login", { body: { username: u, password: p } });
            tokens.setGate(r.access_token);
            onDone(await api<Me>("/verify/me", { auth }));
          } catch (err) {
            tokens.setGate(null);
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

function Scanner({ me, onSignOut }: { me: Me; onSignOut: () => void }) {
  const [res, setRes] = useState<GateCheck | null>(null);
  const [photo, setPhoto] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [count, setCount] = useState(0);
  const [reason, setReason] = useState("");

  const check = useCallback(async (body: { token?: string; code?: string }) => {
    setError(null);
    setBusy(true);
    try {
      const r = await api<GateCheck>("/verify/check", { auth, body });
      setRes(r);
      setPhoto(r.person?.has_photo ? await imageUrl(`/verify/registrations/${r.person.id}/photo.jpg`, auth) : null);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Check failed. Is mobile data on?");
    } finally {
      setBusy(false);
    }
  }, []);

  async function decide(result: string, override_reason?: string) {
    if (!res) return;
    setBusy(true);
    try {
      await api("/verify/entries", {
        auth,
        body: {
          entries: [
            {
              client_id: clientId(),
              registration_id: res.person?.id ?? null,
              card_version: res.person?.card_version ?? null,
              credential: res.credential ?? "card",
              slip_id: res.slip_id,
              result,
              scanned_at: new Date().toISOString(),
              device_id: "web-gate",
              override_reason: override_reason ?? null,
            },
          ],
        },
      });
      if (result === "admitted" || result === "reentry" || result === "manual_override") setCount((c) => c + 1);
      if (photo) URL.revokeObjectURL(photo);
      setRes(null);
      setPhoto(null);
      setCode("");
      setReason("");
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not log the entry.");
    } finally {
      setBusy(false);
    }
  }

  const p = res?.person;
  const admitOk = res && (res.colour === "green");
  return (
    <main className="mx-auto flex w-full max-w-md flex-1 flex-col gap-4 px-4 py-4">
      <header className="flex items-center justify-between text-sm">
        <span>
          Gate · {me.name} {me.supervisor && <b>(supervisor)</b>} · admitted here: {count}
        </span>
        <button className="underline" onClick={onSignOut}>
          Sign out
        </button>
      </header>
      <ErrorBox message={error} />
      {!res ? (
        <>
          <QrScanner paused={busy} onScan={(t) => check({ token: t })} />
          <form
            className="flex gap-2"
            onSubmit={(e) => {
              e.preventDefault();
              if (code.trim()) check({ code: code.trim() });
            }}
          >
            <input className={`${inputCls} flex-1 font-mono uppercase`} placeholder="Or type card code" value={code} onChange={(e) => setCode(e.target.value)} />
            <Button disabled={busy}>Check</Button>
          </form>
        </>
      ) : (
        <section className="flex flex-col gap-3">
          <div className={`rounded-lg px-4 py-3 text-xl font-bold ${BANNER[res.colour]}`} role="status">
            {res.message}
            {res.notes.map((n) => (
              <span key={n} className="block text-sm font-normal">
                {n}
              </span>
            ))}
          </div>
          {p && (
            <>
              <div className="flex gap-3">
                <div className="aspect-[4/5] w-40 shrink-0 overflow-hidden rounded bg-neutral-200">
                  {photo && (
                    // eslint-disable-next-line @next/next/no-img-element
                    <img src={photo} alt={`Photo of ${p.full_name}`} className="h-full w-full object-cover" />
                  )}
                </div>
                <div className="flex flex-col gap-1 text-sm">
                  <span className="text-lg font-semibold leading-tight">{p.full_name}</span>
                  <span className="rounded px-2 py-0.5 text-xs font-semibold text-white" style={{ background: p.institute.colour_hex ?? "#1F5F3A" }}>
                    {p.institute.short_name}
                  </span>
                  <span>{p.category === "FP" ? "Focal Person" : "Student"}</span>
                  <span className="font-mono text-xs">
                    {p.attendee_code} · v{res.scanned_card_version ?? p.card_version}
                    {res.scanned_card_version && res.scanned_card_version !== p.card_version && (
                      <b className="text-red-700"> (current is v{p.card_version})</b>
                    )}
                  </span>
                  <span>
                    {res.credential === "slip" ? <b>Paper slip {res.slip_serial}</b> : "Card"}
                  </span>
                </div>
              </div>
              <dl className="grid grid-cols-[8rem_1fr] gap-x-3 gap-y-1 text-sm">
                <dt className="text-neutral-500">Institute</dt>
                <dd>{p.institute.name}</dd>
                <dt className="text-neutral-500">Studies</dt>
                <dd>
                  {[p.programme, p.department, p.semester && `sem ${p.semester}`].filter(Boolean).join(", ")}
                </dd>
                <dt className="text-neutral-500">Enrollment</dt>
                <dd>{p.enrollment_no ?? "—"}</dd>
                <dt className="text-neutral-500">{p.id_type === "passport" ? "Passport" : "CNIC/B-Form"}</dt>
                <dd className="font-mono">{p.id_masked}</dd>
                <dt className="text-neutral-500">Days</dt>
                <dd>{EVENT_DAYS.filter((d) => p.days & (1 << (d.n - 1))).map((d) => d.label).join(", ")}</dd>
                <dt className="text-neutral-500">Focal person</dt>
                <dd>
                  {p.focal_person.name}
                  {p.focal_person.phone && (
                    <a className="ml-1 text-green-800 underline" href={`tel:${p.focal_person.phone}`}>
                      call
                    </a>
                  )}
                </dd>
                <dt className="text-neutral-500">Today</dt>
                <dd>{res.entries_today.length ? res.entries_today.map((e) => new Date(e.at).toLocaleTimeString("en-GB", { timeZone: "Asia/Karachi", hour: "2-digit", minute: "2-digit" })).join(", ") : "first entry"}</dd>
              </dl>
            </>
          )}
          <div className="flex flex-wrap gap-2">
            {admitOk && (
              <Button disabled={busy} onClick={() => decide(res.suggested_result)} className="flex-1 py-3 text-base">
                Admit
              </Button>
            )}
            <Button variant="danger" disabled={busy} onClick={() => decide(admitOk ? "denied_invalid" : res.suggested_result)} className="flex-1 py-3 text-base">
              {admitOk ? "Deny" : "Deny entry"}
            </Button>
          </div>
          {!admitOk && me.supervisor && p && (
            <form
              className="flex flex-col gap-2 rounded border p-3"
              onSubmit={(e) => {
                e.preventDefault();
                decide("manual_override", reason);
              }}
            >
              <label className="text-sm font-medium">
                Supervisor override (logged)
                <input className={`${inputCls} mt-1 w-full`} required minLength={3} placeholder="Reason, e.g. checked CNIC, card damaged" value={reason} onChange={(e) => setReason(e.target.value)} />
              </label>
              <Button variant="secondary" disabled={busy}>
                Admit with override
              </Button>
            </form>
          )}
        </section>
      )}
    </main>
  );
}
