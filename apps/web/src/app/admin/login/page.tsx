"use client";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { api, ApiError, tokens } from "@/lib/client";
import { Button, ErrorBox, Field, inputCls } from "@/components/ui";

export default function AdminLogin() {
  const router = useRouter();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  return (
    <main className="mx-auto flex w-full max-w-sm flex-1 flex-col gap-4 px-6 py-16">
      <h1 className="text-2xl font-semibold">Organizer sign in</h1>
      <ErrorBox message={error} />
      <form
        className="flex flex-col gap-4"
        onSubmit={async (e) => {
          e.preventDefault();
          setError(null);
          try {
            const r = await api<{ access_token: string }>("/auth/staff/login", { body: { username, password } });
            tokens.setAdmin(r.access_token);
            router.push("/admin/institutes");
          } catch (err) {
            setError(err instanceof ApiError ? err.message : "Sign in failed.");
          }
        }}
      >
        <Field label="Username">
          <input className={inputCls} autoComplete="username" value={username} onChange={(e) => setUsername(e.target.value)} />
        </Field>
        <Field label="Password">
          <input className={inputCls} type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} />
        </Field>
        <Button>Sign in</Button>
      </form>
    </main>
  );
}
