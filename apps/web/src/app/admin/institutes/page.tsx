"use client";
// Admin: institute applications queue and approved institutes (PLAN.md Phase 1, web).
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, ApiError, tokens } from "@/lib/client";
import { STATUS_LABEL, type Application, type ApplicationStatus } from "@/lib/types";
import { ErrorBox } from "@/components/ui";

const TABS: ApplicationStatus[] = ["applied", "changes_requested", "approved", "rejected"];

type InstituteRow = {
  id: string;
  name: string;
  short_name: string;
  colour_hex: string | null;
  seat_quota: number;
  seats_used: number;
  join_code: string | null;
};

export default function AdminInstitutes() {
  const router = useRouter();
  const [tab, setTab] = useState<ApplicationStatus>("applied");
  const [rows, setRows] = useState<Application[]>([]);
  const [seats, setSeats] = useState<Record<string, InstituteRow>>({});
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!tokens.admin()) {
      router.replace("/admin/login");
      return;
    }
    api<Application[]>(`/admin/institute-applications?status=${tab}`, { auth: { admin: true } })
      .then(setRows)
      .catch((e) => {
        if (e instanceof ApiError && e.status === 401) router.replace("/admin/login");
        else setError(e.message);
      });
    if (tab === "approved")
      api<InstituteRow[]>("/admin/institutes", { auth: { admin: true } })
        .then((r) => setSeats(Object.fromEntries(r.map((x) => [x.id, x]))))
        .catch(() => undefined);
  }, [tab, router]);

  return (
    <main className="mx-auto flex w-full max-w-5xl flex-1 flex-col gap-6 px-6 py-10">
      <div className="flex items-center justify-between">
        <h1 className="text-2xl font-semibold">Institutes</h1>
        <nav className="flex flex-wrap gap-2 text-sm">
          <Link className="rounded bg-green-800 px-3 py-2 text-white hover:bg-green-900" href="/admin/institutes/new">
            Add institute and focal person
          </Link>
          <Link className="rounded border px-3 py-2 hover:bg-neutral-50" href="/admin/seats">
            Seats and seat requests
          </Link>
          <Link className="rounded border px-3 py-2 hover:bg-neutral-50" href="/admin/registrations">
            Registrations
          </Link>
          <Link className="rounded border px-3 py-2 hover:bg-neutral-50" href="/admin/slips">
            Paper slips
          </Link>
          <Link className="rounded border px-3 py-2 hover:bg-neutral-50" href="/admin/walk-ins">
            Walk-ins
          </Link>
          <Link className="rounded border px-3 py-2 hover:bg-neutral-50" href="/admin/staff">
            Staff
          </Link>
          <Link className="rounded border px-3 py-2 hover:bg-neutral-50" href="/admin/exports">
            Security export
          </Link>
        </nav>
      </div>
      <nav className="flex gap-2 border-b">
        {TABS.map((t) => (
          <button
            key={t}
            onClick={() => setTab(t)}
            className={`-mb-px border-b-2 px-3 py-2 text-sm ${tab === t ? "border-green-800 font-semibold" : "border-transparent"}`}
          >
            {STATUS_LABEL[t]}
          </button>
        ))}
      </nav>
      <ErrorBox message={error} />
      {rows.length === 0 ? (
        <p className="text-sm text-neutral-500">Nothing here.</p>
      ) : (
        <table className="w-full text-left text-sm">
          <thead className="border-b text-neutral-500">
            <tr>
              <th className="py-2">Institute</th>
              <th>Focal person</th>
              <th>{tab === "approved" ? "Seats used" : "Seats asked"}</th>
              <th>{tab === "approved" ? "Join code" : "Submitted"}</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((a) => (
              <tr key={a.id} className="border-b hover:bg-neutral-50">
                <td className="py-2">
                  <Link className="flex items-center gap-2 underline" href={`/admin/institutes/${a.id}`}>
                    {a.institute.colour_hex && (
                      <span className="inline-block h-4 w-4 rounded" style={{ background: a.institute.colour_hex }} />
                    )}
                    {a.institute.name} ({a.institute.short_code})
                  </Link>
                </td>
                <td>
                  {a.focal.full_name}, {a.focal.designation}
                </td>
                <td>
                  {tab === "approved"
                    ? `${seats[a.id]?.seats_used ?? "…"} / ${a.seat_quota}`
                    : (a.seats_requested ?? "default")}
                </td>
                <td className="font-mono">
                  {tab === "approved"
                    ? a.join_code
                    : a.submitted_at && new Date(a.submitted_at).toLocaleString("en-PK", { timeZone: "Asia/Karachi" })}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </main>
  );
}
