"use client";
// "Register your institute" (docs/INSTITUTES_AND_FOCAL_PERSONS.md §2): email OTP, details, logo with colour
// swatches, focal person photo, submit. One application per verified email.
import { useCallback, useEffect, useState } from "react";
import { api, ApiError, tokens } from "@/lib/client";
import { STATUS_LABEL, type Application } from "@/lib/types";
import { Button, DATA_NOTICE, ErrorBox, Field, inputCls } from "@/components/ui";
import { ApplicationForm } from "@/components/institute-application";

const fetchMine = () => api<Application[]>("/institute-applications/mine", { auth: { application: true } });

export default function ApplyPage() {
  const [step, setStep] = useState<"email" | "otp" | "app">("email");
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [app, setApp] = useState<Application | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const showMine = useCallback((mine: Application[]) => {
    setApp(mine.find((a) => a.status !== "rejected") ?? mine[0] ?? null);
    setStep("app");
  }, []);
  const loadMine = useCallback(async () => showMine(await fetchMine()), [showMine]);

  useEffect(() => {
    if (!tokens.application()) return;
    fetchMine()
      .then(showMine)
      .catch(() => tokens.setApplication(null));
  }, [showMine]);

  async function run(fn: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await fn();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Something went wrong. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-6 px-6 py-12">
      <header>
        <h1 className="text-2xl font-semibold">Register your institute</h1>
        <p className="text-sm text-neutral-600">
          Greening the Capital Conference, 19–21 January 2027. Universities, colleges and research institutes each
          apply with one focal person. The organizers review applications, usually within 24 hours.
        </p>
      </header>
      <ErrorBox message={error} />

      {step === "email" && (
        <form
          className="flex flex-col gap-4"
          onSubmit={(e) => {
            e.preventDefault();
            run(async () => {
              await api("/institute-applications/otp/request", { body: { email } });
              setStep("otp");
            });
          }}
        >
          <Field label="Your email" hint="Official or personal. We send a 6-digit code to this address and it becomes your login.">
            <input className={inputCls} type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </Field>
          <Button disabled={busy}>Send code</Button>
        </form>
      )}

      {step === "otp" && (
        <form
          className="flex flex-col gap-4"
          onSubmit={(e) => {
            e.preventDefault();
            run(async () => {
              const r = await api<{ application_token: string }>("/institute-applications/otp/verify", {
                body: { email, code },
              });
              tokens.setApplication(r.application_token);
              await loadMine();
            });
          }}
        >
          <Field label={`Code sent to ${email}`}>
            <input
              className={inputCls}
              inputMode="numeric"
              autoComplete="one-time-code"
              maxLength={6}
              required
              value={code}
              onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
            />
          </Field>
          <div className="flex gap-2">
            <Button disabled={busy || code.length !== 6}>Verify</Button>
            <Button type="button" variant="secondary" onClick={() => setStep("email")}>
              Change email
            </Button>
          </div>
        </form>
      )}

      {step === "app" &&
        (app && !["draft", "changes_requested"].includes(app.status) ? (
          <StatusView app={app} />
        ) : (
          <ApplicationForm app={app} auth={{ application: true }} onSaved={setApp} run={run} busy={busy} />
        ))}

      <p className="text-xs text-neutral-500">{DATA_NOTICE}</p>
    </main>
  );
}

function StatusView({ app }: { app: Application }) {
  return (
    <section className="flex flex-col gap-3 rounded border p-4">
      <h2 className="text-lg font-semibold">{app.institute.name}</h2>
      <p>
        Status: <strong>{STATUS_LABEL[app.status]}</strong>
      </p>
      {app.status === "applied" && <p className="text-sm">We will email you when the organizers have decided.</p>}
      {app.status === "approved" && (
        <div className="text-sm">
          <p>
            {app.seat_quota} student seats. Registration link for your students:{" "}
            <span className="font-mono">{app.join_link}</span> (code <span className="font-mono">{app.join_code}</span>)
          </p>
          <p>Check your email for the link to set your password.</p>
        </div>
      )}
      {app.review_note && <p className="text-sm">Note from the organizers: {app.review_note}</p>}
    </section>
  );
}
