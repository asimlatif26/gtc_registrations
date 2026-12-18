"use client";
// /me: the student's own registration. Sign in by email code, add photo + ID card, submit, see status.
import Link from "next/link";
import { Suspense, useCallback, useEffect, useState } from "react";
import { API_URL } from "@/lib/api";
import { api, ApiError, tokens } from "@/lib/client";
import { EVENT_DAYS, REG_STATUS_LABEL, type MyRegistration, type RegistrationStatus } from "@/lib/types";
import { Button, DATA_NOTICE, ErrorBox } from "@/components/ui";
import { EmailCodeSignIn, formFromRegistration, InstituteBand, StudentForm, toPayload, Uploads } from "@/components/student";

const auth = { registrant: true };

const TONE: Record<RegistrationStatus, string> = {
  draft: "border-amber-300 bg-amber-50 text-amber-900",
  submitted: "border-sky-300 bg-sky-50 text-sky-900",
  waitlisted: "border-amber-300 bg-amber-50 text-amber-900",
  changes_requested: "border-amber-300 bg-amber-50 text-amber-900",
  approved: "border-green-300 bg-green-50 text-green-900",
  rejected: "border-red-300 bg-red-50 text-red-900",
  revoked: "border-red-300 bg-red-50 text-red-900",
  withdrawn: "border-neutral-300 bg-neutral-50 text-neutral-800",
};

export default function MePage() {
  return (
    <Suspense fallback={<main className="p-10">Loading…</main>}>
      <Me />
    </Suspense>
  );
}

function Me() {
  const [reg, setReg] = useState<MyRegistration | null>(null);
  const [state, setState] = useState<"loading" | "signin" | "none" | "ready">("loading");
  const [editing, setEditing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [version, setVersion] = useState(0);
  const load = useCallback(() => setVersion((v) => v + 1), []);

  useEffect(() => {
    api<MyRegistration>("/me/registrations/current", { auth })
      .then((r) => {
        setReg(r);
        setState("ready");
      })
      .catch((e) => {
        // 401 = expired token, 422 = no token header yet
        if (e instanceof ApiError && (e.status === 401 || e.status === 422)) {
          tokens.setRegistrant(null);
          setState("signin");
        } else if (e instanceof ApiError && e.status === 404) setState("none");
        else setError("Could not load your registration.");
      });
  }, [version]);

  async function act(path: string, confirmText?: string) {
    if (confirmText && !window.confirm(confirmText)) return;
    setError(null);
    setBusy(true);
    try {
      setReg(await api<MyRegistration>(path, { auth, method: "POST" }));
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Something went wrong.");
    } finally {
      setBusy(false);
    }
  }

  if (state === "loading") return <main className="p-10">Loading…</main>;
  if (state === "signin")
    return (
      <main className="mx-auto flex w-full max-w-sm flex-1 flex-col gap-4 px-6 py-16">
        <h1 className="text-2xl font-semibold">Your registration</h1>
        <p className="text-sm text-neutral-600">Sign in with the email you registered with.</p>
        <EmailCodeSignIn onSignedIn={load} />
        <p className="text-sm">
          Not registered yet? Use your institute&apos;s <Link className="text-green-800 underline" href="/join">registration link</Link>.
        </p>
      </main>
    );
  if (state === "none" || !reg)
    return (
      <main className="mx-auto w-full max-w-sm flex-1 px-6 py-16">
        <ErrorBox message={error} />
        <p className="text-sm">
          No registration for this email yet. Use your institute&apos;s{" "}
          <Link className="text-green-800 underline" href="/join">registration link</Link>.
        </p>
      </main>
    );

  const ready = reg.has_photo && reg.has_student_card;
  return (
    <main className="mx-auto flex w-full max-w-2xl flex-1 flex-col gap-6 px-6 py-10">
      <InstituteBand
        name={reg.institute.name}
        shortName={reg.institute.short_name}
        colour={reg.institute.colour_hex}
        logo={reg.institute.logo_url ? `${API_URL}${reg.institute.logo_url}` : null}
      />
      <div className={`rounded-lg border px-4 py-3 ${TONE[reg.status]}`}>
        <p className="font-semibold">{REG_STATUS_LABEL[reg.status]}</p>
        <p className="text-sm">{reg.status_message}</p>
        {reg.review_note && (
          <p className="mt-2 text-sm">
            <b>Note from your focal person:</b> {reg.review_note}
          </p>
        )}
      </div>
      <ErrorBox message={error} />

      {reg.editable && (
        <section className="flex flex-col gap-4">
          <h2 className="text-lg font-semibold">1. Photo and student ID card</h2>
          <Uploads reg={reg} onChange={load} />
        </section>
      )}

      <section className="flex flex-col gap-3">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold">{reg.editable ? "2. Your details" : "Your details"}</h2>
          {reg.editable && !editing && (
            <Button variant="secondary" onClick={() => setEditing(true)}>
              Edit
            </Button>
          )}
        </div>
        {editing ? (
          <StudentForm
            initial={formFromRegistration(reg)}
            editing
            submitLabel="Save changes"
            onSubmit={async (f) => {
              setReg(await api<MyRegistration>("/me/registrations/current", { auth, method: "PATCH", body: toPayload(f) }));
              setEditing(false);
            }}
          />
        ) : (
          <dl className="grid grid-cols-[10rem_1fr] gap-x-4 gap-y-1 text-sm">
            <dt className="text-neutral-500">Name</dt>
            <dd>
              {reg.title ? `${reg.title} ` : ""}
              {reg.full_name}
              {reg.card_name ? ` (card: ${reg.card_name})` : ""}
            </dd>
            <dt className="text-neutral-500">Email</dt>
            <dd>{reg.email}</dd>
            <dt className="text-neutral-500">{reg.id_type === "passport" ? "Passport" : reg.id_type === "bform" ? "B-Form" : "CNIC"}</dt>
            <dd className="font-mono">{reg.id_masked}</dd>
            <dt className="text-neutral-500">Enrollment no.</dt>
            <dd>{reg.enrollment_no}</dd>
            <dt className="text-neutral-500">Studies</dt>
            <dd>
              {reg.programme}, {reg.department}, semester {reg.semester}
            </dd>
            <dt className="text-neutral-500">Days</dt>
            <dd>{EVENT_DAYS.filter((d) => reg.days.includes(d.n)).map((d) => d.label).join(", ")}</dd>
          </dl>
        )}
      </section>

      <div className="flex flex-wrap gap-2 border-t pt-4">
        {reg.editable && (
          <Button disabled={busy || !ready || editing} onClick={() => act("/me/registrations/current/submit")}>
            {reg.status === "changes_requested" ? "Send again for review" : "Submit for review"}
          </Button>
        )}
        {!["withdrawn", "rejected", "revoked"].includes(reg.status) && (
          <Button
            variant="secondary"
            disabled={busy}
            onClick={() =>
              act(
                "/me/registrations/current/withdraw",
                reg.status === "approved"
                  ? "Withdraw? Your seat goes to another student and you can't undo this."
                  : "Withdraw your registration? You can't undo this.",
              )
            }
          >
            Withdraw
          </Button>
        )}
        <Button
          variant="secondary"
          onClick={() => {
            tokens.setRegistrant(null);
            setState("signin");
          }}
        >
          Sign out
        </Button>
      </div>
      {reg.editable && !ready && <p className="text-xs text-neutral-500">Add your photo and student ID card to submit.</p>}
      <p className="text-xs text-neutral-500">{DATA_NOTICE}</p>
    </main>
  );
}
