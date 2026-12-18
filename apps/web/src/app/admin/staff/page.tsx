"use client";
// Admin: event staff accounts (gate, desk, viewer; admins by super admin). People set their own password from the
// emailed link. Deactivating signs them out everywhere at once (lost phone).
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, ApiError, tokens } from "@/lib/client";
import { Button, ErrorBox, Field, inputCls } from "@/components/ui";

const auth = { admin: true };
type Staff = { id: string; username: string; name: string; role: string; active: boolean; valid_until: string | null; has_password: boolean };

export default function StaffPage() {
  const router = useRouter();
  const [rows, setRows] = useState<Staff[]>([]);
  const [form, setForm] = useState({ username: "", name: "", role: "gate", valid_until: "2027-01-22" });
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    if (!tokens.admin()) {
      router.replace("/admin/login");
      return;
    }
    api<Staff[]>("/admin/staff", { auth })
      .then(setRows)
      .catch((e) => (e instanceof ApiError && e.status === 401 ? router.replace("/admin/login") : setError("Could not load.")));
  }, [router, version]);

  return (
    <main className="mx-auto flex w-full max-w-4xl flex-1 flex-col gap-6 px-6 py-10">
      <Link href="/admin/institutes" className="text-sm text-green-800 underline">
        ← Institutes
      </Link>
      <h1 className="text-2xl font-semibold">Staff accounts</h1>
      <ErrorBox message={error} />
      {notice && <p className="rounded border border-green-200 bg-green-50 px-3 py-2 text-sm text-green-900">{notice}</p>}
      <form
        className="grid gap-3 rounded-lg border p-4 sm:grid-cols-[1fr_1fr_8rem_10rem_auto] sm:items-end"
        onSubmit={async (e) => {
          e.preventDefault();
          setError(null);
          try {
            await api("/admin/staff", {
              auth,
              body: { ...form, valid_until: form.valid_until ? new Date(`${form.valid_until}T23:59:00+05:00`).toISOString() : null },
            });
            setNotice(`Account created. ${form.username} gets an email to set a password.`);
            setForm({ ...form, username: "", name: "" });
            setVersion((v) => v + 1);
          } catch (err) {
            setError(err instanceof ApiError ? err.message : "Could not create.");
          }
        }}
      >
        <Field label="Email (username)">
          <input className={inputCls} type="email" required value={form.username} onChange={(e) => setForm({ ...form, username: e.target.value })} />
        </Field>
        <Field label="Name">
          <input className={inputCls} required value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} />
        </Field>
        <Field label="Role">
          <select className={inputCls} value={form.role} onChange={(e) => setForm({ ...form, role: e.target.value })}>
            <option value="gate">Gate</option>
            <option value="desk">Help desk</option>
            <option value="viewer">Viewer</option>
            <option value="admin">Admin</option>
          </select>
        </Field>
        <Field label="Valid until">
          <input className={inputCls} type="date" value={form.valid_until} onChange={(e) => setForm({ ...form, valid_until: e.target.value })} />
        </Field>
        <Button>Create</Button>
      </form>
      <table className="w-full text-left text-sm [&_td]:px-2 [&_th]:px-2">
        <thead className="border-b text-neutral-500">
          <tr>
            <th className="py-2">Name</th>
            <th>Role</th>
            <th>Status</th>
            <th>Valid until</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {rows.map((r) => (
            <tr key={r.id} className="border-b">
              <td className="py-2">
                {r.name}
                <span className="block text-xs text-neutral-500">{r.username}</span>
              </td>
              <td>{r.role}</td>
              <td>{!r.active ? "deactivated" : r.has_password ? "active" : "waiting for password"}</td>
              <td>{r.valid_until ? new Date(r.valid_until).toLocaleDateString("en-GB", { timeZone: "Asia/Karachi" }) : "—"}</td>
              <td>
                {r.active && (
                  <Button
                    className="py-1"
                    variant="danger"
                    onClick={async () => {
                      if (!window.confirm(`Deactivate ${r.name}? They are signed out everywhere.`)) return;
                      try {
                        await api(`/admin/staff/${r.id}/deactivate`, { auth, method: "POST" });
                        setVersion((v) => v + 1);
                      } catch (err) {
                        setError(err instanceof ApiError ? err.message : "Failed.");
                      }
                    }}
                  >
                    Deactivate
                  </Button>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </main>
  );
}
