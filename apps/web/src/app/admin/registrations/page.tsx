"use client";
// Admin: find any registration; approve on a focal person's behalf, re-issue a card (wrong details / lost),
// revoke. Re-issue requests from focal persons are listed first. IDs stay masked.
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, ApiError, download, tokens } from "@/lib/client";
import { REG_STATUS_LABEL, type AdminRegistration } from "@/lib/types";
import { Button, ErrorBox, inputCls } from "@/components/ui";

const auth = { admin: true };

export default function AdminRegistrationsPage() {
  const router = useRouter();
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [rows, setRows] = useState<AdminRegistration[]>([]);
  const [requests, setRequests] = useState<AdminRegistration[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    if (!tokens.admin()) {
      router.replace("/admin/login");
      return;
    }
    const fail = (e: unknown) => {
      if (e instanceof ApiError && e.status === 401) router.replace("/admin/login");
      else setError(e instanceof ApiError ? e.message : "Could not load.");
    };
    api<AdminRegistration[]>("/admin/reissue-requests", { auth }).then(setRequests).catch(fail);
    if (query) api<AdminRegistration[]>(`/admin/registrations?q=${encodeURIComponent(query)}`, { auth }).then(setRows).catch(fail);
  }, [router, query, version]);

  async function act(r: AdminRegistration, action: "approve" | "reissue" | "revoke") {
    let body: unknown;
    if (action !== "approve") {
      const reason = window.prompt(action === "reissue" ? `Why re-issue ${r.full_name}'s card?` : `Why revoke ${r.full_name}?`, r.reissue_request_reason ?? "");
      if (!reason || reason.trim().length < 3) return;
      body = { reason };
    }
    setError(null);
    try {
      await api(`/admin/registrations/${r.id}/${action}`, { auth, method: "POST", body });
      setNotice(`${r.full_name}: ${action === "approve" ? "approved" : action === "reissue" ? "card re-issued" : "revoked"}.`);
      setVersion((v) => v + 1);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Failed.");
    }
  }

  const table = (list: AdminRegistration[]) => (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[52rem] text-left text-sm [&_td]:px-2 [&_th]:px-2">
        <thead className="border-b text-neutral-500">
          <tr>
            <th className="py-2">Name</th>
            <th>Institute</th>
            <th>Code</th>
            <th>Status</th>
            <th>Card</th>
            <th />
          </tr>
        </thead>
        <tbody>
          {list.map((r) => (
            <tr key={r.id} className="border-b align-top">
              <td className="py-2">
                <span className="font-medium">{r.full_name}</span>
                {r.category === "FP" && <span className="ml-1 rounded bg-neutral-200 px-1 text-xs">focal</span>}
                <span className="block text-xs text-neutral-500">
                  {r.email} · {r.id_masked}
                  {r.enrollment_no ? ` · ${r.enrollment_no}` : ""}
                </span>
                {r.reissue_request_reason && <span className="block text-xs text-amber-800">Re-issue asked: “{r.reissue_request_reason}”</span>}
              </td>
              <td>{r.institute}</td>
              <td className="font-mono text-xs">{r.attendee_code ?? "—"}</td>
              <td>{REG_STATUS_LABEL[r.status]}</td>
              <td className="text-xs">
                {r.card_version ? `v${r.card_version}` : "—"}
                {r.printed ? " · printed" : ""}
                {r.handed_over_at ? " · handed over" : ""}
              </td>
              <td className="whitespace-nowrap">
                {(r.status === "submitted" || r.status === "waitlisted") && (
                  <Button className="py-1" onClick={() => act(r, "approve")}>
                    Approve
                  </Button>
                )}
                {r.status === "approved" && (
                  <span className="flex gap-1">
                    <Button
                      className="py-1"
                      variant="secondary"
                      onClick={() => download(`/admin/registrations/${r.id}/card.zip`, auth, "card.zip").catch((e) => setError(e.message))}
                    >
                      Card JPEG
                    </Button>
                    <Button className="py-1" variant="secondary" onClick={() => act(r, "reissue")}>
                      Re-issue
                    </Button>
                    <Button className="py-1" variant="danger" onClick={() => act(r, "revoke")}>
                      Revoke
                    </Button>
                  </span>
                )}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );

  return (
    <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-6 px-6 py-10">
      <Link href="/admin/institutes" className="text-sm text-green-800 underline">
        ← Institutes
      </Link>
      <h1 className="text-2xl font-semibold">Registrations</h1>
      <ErrorBox message={error} />
      {notice && <p className="rounded border border-green-200 bg-green-50 px-3 py-2 text-sm text-green-900">{notice}</p>}
      {requests.length > 0 && (
        <section className="flex flex-col gap-2">
          <h2 className="text-lg font-semibold">Re-issue requests ({requests.length})</h2>
          {table(requests)}
        </section>
      )}
      <form
        className="flex gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          setQuery(q.trim());
        }}
      >
        <input className={`${inputCls} flex-1`} placeholder="Name, email, attendee code or enrollment number" value={q} onChange={(e) => setQ(e.target.value)} />
        <Button>Search</Button>
      </form>
      {query && (rows.length ? table(rows) : <p className="text-sm text-neutral-500">No matches.</p>)}
    </main>
  );
}
