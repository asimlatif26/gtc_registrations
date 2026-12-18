"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api, ApiError, tokens } from "@/lib/client";
import { Button, ErrorBox, Field, inputCls } from "@/components/ui";

export default function FocalLogin() {
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  return (
    <main className="mx-auto flex w-full max-w-sm flex-1 flex-col gap-4 px-6 py-16">
      <h1 className="text-2xl font-semibold">Focal person sign in</h1>
      <p className="text-sm text-neutral-600">Use the official email you applied with and the password you set from the welcome email.</p>
      <ErrorBox message={error} />
      <form
        className="flex flex-col gap-4"
        onSubmit={async (e) => {
          e.preventDefault();
          setError(null);
          setBusy(true);
          try {
            const r = await api<{ access_token: string }>("/auth/staff/login", { body: { username, password } });
            tokens.setFocal(r.access_token);
            try {
              await api("/focal/overview", { auth: { focal: true } });
            } catch (err) {
              tokens.setFocal(null);
              throw err;
            }
            router.push("/institute");
          } catch (err) {
            setError(err instanceof ApiError ? err.message : "Sign in failed.");
          } finally {
            setBusy(false);
          }
        }}
      >
        <Field label="Email">
          <input className={inputCls} type="email" autoComplete="username" required value={username} onChange={(e) => setUsername(e.target.value)} />
        </Field>
        <Field label="Password">
          <input className={inputCls} type="password" autoComplete="current-password" required value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <Button disabled={busy}>{busy ? "Signing in…" : "Sign in"}</Button>
      </form>
    </main>
  );
}
