"use client";
// Admin seat dashboard (PLAN.md phase 2): every approved institute's quota, use and queue, quota edits, and
// focal persons' seat requests (grant all, part or none).
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, ApiError, tokens } from "@/lib/client";
import type { AdminInstituteRow } from "@/lib/types";
import { Button, ErrorBox, inputCls } from "@/components/ui";

const auth = { admin: true };

export default function AdminSeatsPage() {
  const router = useRouter();
  const [rows, setRows] = useState<AdminInstituteRow[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  const refresh = () => setVersion((v) => v + 1);

  useEffect(() => {
    if (!tokens.admin()) {
      router.replace("/admin/login");
      return;
    }
    api<AdminInstituteRow[]>("/admin/institutes", { auth })
      .then(setRows)
      .catch((e) => {
        if (e instanceof ApiError && e.status === 401) router.replace("/admin/login");
        else setError(e instanceof ApiError ? e.message : "Could not load.");
      });
  }, [router, version]);

  const totals = rows.reduce(
    (t, r) => ({
      quota: t.quota + r.seat_quota,
      used: t.used + r.seats_used,
      pending: t.pending + r.counts.submitted,
      waitlist: t.waitlist + r.counts.waitlisted,
    }),
    { quota: 0, used: 0, pending: 0, waitlist: 0 },
  );
  const requests = rows.filter((r) => r.pending_seat_request);

  return (
    <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-6 px-6 py-10">
      <Link href="/admin/institutes" className="text-sm text-green-800 underline">
        ← Institutes
      </Link>
      <h1 className="text-2xl font-semibold">Seats</h1>
      <p className="text-sm text-neutral-600">
        {rows.length} institutes · {totals.used} of {totals.quota} seats used · {totals.pending} pending review ·{" "}
        {totals.waitlist} waitlisted
      </p>
      <ErrorBox message={error} />
      {notice && <p className="rounded border border-green-200 bg-green-50 px-3 py-2 text-sm text-green-900">{notice}</p>}

      {requests.length > 0 && (
        <section className="flex flex-col gap-3">
          <h2 className="text-lg font-semibold">Seat requests ({requests.length})</h2>
          {requests.map((r) => (
            <RequestRow
              key={r.pending_seat_request!.id}
              row={r}
              onDone={(m) => {
                setNotice(m);
                refresh();
              }}
              onError={setError}
            />
          ))}
        </section>
      )}

      <div className="overflow-x-auto">
        <table className="w-full min-w-[60rem] text-left text-sm [&_td]:px-3 [&_th]:px-3">
          <thead className="border-b text-neutral-500">
            <tr>
              <th className="py-2">Institute</th>
              <th>Seats used</th>
              <th className="text-right">Pending</th>
              <th className="text-right">Waitlist</th>
              <th className="text-right">Changes asked</th>
              <th className="text-right">Printed</th>
              <th className="text-right">Handed over</th>
              <th>Quota</th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => {
              const pct = r.seat_quota ? Math.min(100, Math.round((r.seats_used / r.seat_quota) * 100)) : 0;
              return (
                <tr key={r.id} className="border-b">
                  <td className="py-2">
                    <span className="mr-2 inline-block h-3 w-3 rounded-sm align-middle" style={{ background: r.colour_hex ?? "#ccc" }} />
                    <Link className="font-medium hover:underline" href={`/admin/institutes/${r.id}`}>
                      {r.short_name}
                    </Link>{" "}
                    <span className="text-neutral-500">{r.name}</span>
                  </td>
                  <td>
                    <div className="flex items-center gap-2">
                      <div className="h-2 w-24 overflow-hidden rounded bg-neutral-200">
                        <div className={`h-full ${pct >= 100 ? "bg-red-700" : "bg-green-800"}`} style={{ width: `${pct}%` }} />
                      </div>
                      <span className="tabular-nums">
                        {r.seats_used}/{r.seat_quota}
                      </span>
                    </div>
                  </td>
                  <td className="text-right tabular-nums">{r.counts.submitted}</td>
                  <td className="text-right tabular-nums">{r.counts.waitlisted}</td>
                  <td className="text-right tabular-nums">{r.counts.changes_requested}</td>
                  <td className="text-right tabular-nums">
                    {r.cards.printed}/{r.cards.approved}
                  </td>
                  <td className={`text-right tabular-nums ${r.cards.handed_over < r.cards.approved ? "text-amber-800" : ""}`}>
                    {r.cards.handed_over}/{r.cards.approved}
                  </td>
                  <td>
                    <QuotaEditor row={r} onSaved={refresh} onError={setError} />
                  </td>
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </main>
  );
}

function QuotaEditor({ row, onSaved, onError }: { row: AdminInstituteRow; onSaved: () => void; onError: (m: string) => void }) {
  const [v, setV] = useState(String(row.seat_quota));
  const dirty = Number(v) !== row.seat_quota;
  return (
    <form
      className="flex items-center gap-2"
      onSubmit={async (e) => {
        e.preventDefault();
        try {
          await api(`/admin/institutes/${row.id}/seats`, { auth, method: "PATCH", body: { seat_quota: Number(v) } });
          onSaved();
        } catch (err) {
          onError(err instanceof ApiError ? err.message : "Could not change the quota.");
        }
      }}
    >
      <input
        aria-label={`Seat quota for ${row.short_name}`}
        className={`${inputCls} w-20 py-1`}
        type="number"
        min={row.seats_used}
        value={v}
        onChange={(e) => setV(e.target.value)}
      />
      {dirty && <Button className="py-1">Save</Button>}
    </form>
  );
}

function RequestRow({
  row,
  onDone,
  onError,
}: {
  row: AdminInstituteRow;
  onDone: (m: string) => void;
  onError: (m: string) => void;
}) {
  const req = row.pending_seat_request!;
  const [granted, setGranted] = useState(String(req.requested_extra));
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  async function decide(n: number) {
    setBusy(true);
    try {
      await api(`/admin/seat-requests/${req.id}/decide`, { auth, body: { granted: n, note: note || null } });
      onDone(n ? `${row.short_name}: ${n} seats granted.` : `${row.short_name}: request declined.`);
    } catch (e) {
      onError(e instanceof ApiError ? e.message : "Could not decide.");
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="flex flex-wrap items-end gap-3 rounded-lg border p-3 text-sm">
      <div className="min-w-48 flex-1">
        <p className="font-medium">
          {row.short_name} asks for {req.requested_extra} more seats
        </p>
        <p className="text-neutral-600">“{req.reason}”</p>
        <p className="text-xs text-neutral-500">
          Now {row.seats_used}/{row.seat_quota} used, {row.counts.waitlisted} waitlisted, {row.counts.submitted} pending
        </p>
      </div>
      <label className="flex flex-col gap-1">
        <span className="text-xs">Grant</span>
        <input className={`${inputCls} w-20 py-1`} type="number" min={0} value={granted} onChange={(e) => setGranted(e.target.value)} />
      </label>
      <label className="flex flex-1 flex-col gap-1">
        <span className="text-xs">Note to the focal person (optional)</span>
        <input className={`${inputCls} py-1`} value={note} onChange={(e) => setNote(e.target.value)} />
      </label>
      <Button className="py-1" disabled={busy || Number(granted) < 1} onClick={() => decide(Number(granted))}>
        Grant {granted}
      </Button>
      <Button className="py-1" variant="secondary" disabled={busy} onClick={() => decide(0)}>
        Decline
      </Button>
    </div>
  );
}
