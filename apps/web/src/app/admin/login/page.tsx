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
      <p className="text-sm opacity-70">For admins and super admins. Focal persons use the institute sign-in.</p>
      <ErrorBox message={error} />
      <form
        className="flex flex-col gap-4"
        onSubmit={async (e) => {
          e.preventDefault();
          setError(null);
          try {
            const r = await api<{ access_token: string; role: string }>("/auth/staff/login", {
              body: { username, password },
            });
            if (r.role === "admin" || r.role === "super_admin") {
              tokens.setAdmin(r.access_token);
              router.push("/admin/institutes");
            } else {
              // Not an organizer account: point to the right sign-in page (that page signs them in itself).
              const where: Record<string, [string, string]> = {
                focal_person: ["/institute/login", "Focal persons sign in on the institute page."],
                desk: ["/desk", "Help desk staff sign in on the help desk page."],
                gate: ["/gate", "Gate staff sign in on the gate page or the app."],
              };
              const [href, msg] = where[r.role] ?? ["/", "This account has no organizer access."];
              setError(msg);
              setTimeout(() => router.push(href), 1500);
            }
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
