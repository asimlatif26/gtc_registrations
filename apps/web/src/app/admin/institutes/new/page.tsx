"use client";
// Organizers enter an institute and its focal person themselves (no email code). Same form and checks as
// /institute/apply; the result is a submitted application that is approved on the usual review page, which creates
// the focal person's sign-in and issues their card (DECISIONS G3).
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, ApiError, tokens } from "@/lib/client";
import type { Application } from "@/lib/types";
import { Button, ErrorBox, Field, inputCls } from "@/components/ui";
import { ApplicationForm } from "@/components/institute-application";

export default function AdminNewInstitute() {
  const router = useRouter();
  const [email, setEmail] = useState("");
  const [name, setName] = useState("");
  const [token, setToken] = useState<string | null>(null);
  const [app, setApp] = useState<Application | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!tokens.admin()) router.replace("/admin/login");
  }, [router]);

  async function run(fn: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await fn();
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) router.replace("/admin/login");
      setError(e instanceof ApiError ? e.message : "Something went wrong. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-6 px-6 py-10">
      <header>
        <h1 className="text-2xl font-semibold">Add institute and focal person</h1>
        <p className="text-sm text-neutral-600">
          Use this only when a focal person can&apos;t register themselves online. Fill in the same details the focal person would, then approve the
          institute on its review page. Approval creates the focal person&apos;s sign-in (emailed to them) and issues
          their card.
        </p>
      </header>
      <ErrorBox message={error} />

      {!token && (
        <form
          className="flex flex-col gap-4"
          onSubmit={(e) => {
            e.preventDefault();
            run(async () => {
              const r = await api<{ application_token: string }>("/admin/institute-applications/on-behalf", {
                body: { email },
                auth: { admin: true },
              });
              const mine = await api<Application[]>("/institute-applications/mine", {
                auth: { applicationToken: r.application_token },
              });
              setApp(mine.find((a) => a.status !== "rejected") ?? null);
              setToken(r.application_token);
            });
          }}
        >
          <Field label="Focal person's full name" hint="e.g. Dr. Qasim Hayat">
            <input className={inputCls} required minLength={3} value={name} onChange={(e) => setName(e.target.value)} />
          </Field>
          <Field label="Focal person's email" hint="Their sign-in. Any email works, official or personal.">
            <input className={inputCls} type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </Field>
          <Button disabled={busy} className="self-start">
            Continue
          </Button>
        </form>
      )}

      {token && app && !["draft", "changes_requested"].includes(app.status) && (
        <section className="flex flex-col gap-3 rounded border p-4">
          <h2 className="text-lg font-semibold">{app.institute.name}</h2>
          <p className="text-sm">
            {app.status === "approved"
              ? "Approved. The focal person's card has been issued."
              : `Submitted for ${email}. Approve it to create the focal person's sign-in and card.`}
          </p>
          <Link className="self-start rounded bg-green-800 px-3 py-2 text-sm text-white hover:bg-green-900" href={`/admin/institutes/${app.id}`}>
            {app.status === "approved" ? "Open institute" : "Review and approve"}
          </Link>
        </section>
      )}

      {token && (!app || ["draft", "changes_requested"].includes(app.status)) && (
        <ApplicationForm app={app} auth={{ applicationToken: token }} focalName={name} onSaved={setApp} run={run} busy={busy} />
      )}
    </main>
  );
}
