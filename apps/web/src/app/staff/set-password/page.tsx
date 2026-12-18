"use client";
// Welcome-email link: /staff/set-password#<token>. The token is in the URL fragment, which browsers never send
// to the server, so it can't end up in access logs (PROJECT_RULES.md rule 2).
import Link from "next/link";
import { useEffect, useState, useSyncExternalStore } from "react";
import { api, ApiError } from "@/lib/client";
import { Button, ErrorBox, Field, inputCls } from "@/components/ui";

let cachedToken: string | null | undefined;
const readToken = () => (cachedToken ??= window.location.hash.slice(1) || null);
const noop = () => () => {};

export default function SetPassword() {
  const token = useSyncExternalStore(noop, readToken, () => null);
  const [pw, setPw] = useState("");
  const [pw2, setPw2] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  useEffect(() => {
    // Drop the token from the address bar once read.
    if (window.location.hash) history.replaceState(null, "", window.location.pathname);
  }, []);

  return (
    <main className="mx-auto flex w-full max-w-sm flex-1 flex-col gap-4 px-6 py-16">
      <h1 className="text-2xl font-semibold">Set your password</h1>
      <ErrorBox message={error} />
      {done ? (
        <p>Your password is set. <Link className="text-green-800 underline" href="/institute/login">Sign in to your institute dashboard</Link>.</p>
      ) : !token ? (
        <p className="text-sm">Open this page from the link in your welcome email.</p>
      ) : (
        <form
          className="flex flex-col gap-4"
          onSubmit={async (e) => {
            e.preventDefault();
            if (pw !== pw2) return setError("The passwords are different.");
            try {
              await api("/auth/staff/set-password", { body: { token, password: pw } });
              setDone(true);
            } catch (err) {
              setError(err instanceof ApiError ? err.message : "Failed.");
            }
          }}
        >
          <Field label="New password" hint="At least 10 characters">
            <input className={inputCls} type="password" autoComplete="new-password" value={pw} onChange={(e) => setPw(e.target.value)} />
          </Field>
          <Field label="Repeat password">
            <input className={inputCls} type="password" autoComplete="new-password" value={pw2} onChange={(e) => setPw2(e.target.value)} />
          </Field>
          <Button disabled={pw.length < 10}>Set password</Button>
        </form>
      )}
    </main>
  );
}
