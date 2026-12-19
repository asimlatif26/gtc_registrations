"use client";
// Admin: every registered participant (filter by institute / status, search), 100 per page; approve on a focal
// person's behalf, re-issue a card (wrong details / lost), revoke. Re-issue requests are listed first. IDs stay masked.
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, ApiError, download, tokens } from "@/lib/client";
import { REG_STATUS_LABEL, type AdminRegistration, type RegistrationStatus } from "@/lib/types";
import { Button, ErrorBox, inputCls } from "@/components/ui";

const auth = { admin: true };
const PAGE = 100;
const STATUSES: RegistrationStatus[] = ["submitted", "waitlisted", "changes_requested", "approved", "rejected", "revoked", "withdrawn"];

type InstituteOption = { id: string; short_name: string; name: string };

export default function AdminRegistrationsPage() {
  const router = useRouter();
  const [q, setQ] = useState("");
  const [query, setQuery] = useState("");
  const [institute, setInstitute] = useState("");
  const [status, setStatus] = useState<RegistrationStatus | "">("");
  const [institutes, setInstitutes] = useState<InstituteOption[]>([]);
  const [rows, setRows] = useState<AdminRegistration[]>([]);
  const [hasMore, setHasMore] = useState(false);
  const [loading, setLoading] = useState(true);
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
    setLoading(true);
    api<AdminRegistration[]>(`/admin/registrations?${filterParams(0)}`, { auth })
      .then((r) => {
        setRows(r);
        setHasMore(r.length === PAGE);
      })
      .catch(fail)
      .finally(() => setLoading(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [router, query, institute, status, version]);

  useEffect(() => {
    if (!tokens.admin()) return;
    api<InstituteOption[]>("/admin/institutes", { auth })
      .then((l) => setInstitutes([...l].sort((a, b) => a.short_name.localeCompare(b.short_name))))
      .catch(() => undefined);
  }, []);

  function filterParams(offset: number) {
    const p = new URLSearchParams({ limit: String(PAGE), offset: String(offset) });
    if (query) p.set("q", query);
    if (institute) p.set("institute", institute);
    if (status) p.set("status", status);
    return p.toString();
  }

  async function loadMore() {
    setLoading(true);
    try {
      const more = await api<AdminRegistration[]>(`/admin/registrations?${filterParams(rows.length)}`, { auth });
      setRows((r) => [...r, ...more]);
      setHasMore(more.length === PAGE);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not load.");
    } finally {
      setLoading(false);
    }
  }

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
              <td className="font-mono text-xs whitespace-nowrap">{r.attendee_code ?? "—"}</td>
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
      <h1 className="text-2xl font-semibold">Registrations</h1>
      <ErrorBox message={error} />
      {notice && <p className="rounded border border-green-200 bg-green-50 px-3 py-2 text-sm text-green-900">{notice}</p>}
      {requests.length > 0 && (
        <section className="flex flex-col gap-2">
          <h2 className="text-lg font-semibold">Re-issue requests ({requests.length})</h2>
          {table(requests)}
        </section>
      )}
      <section className="flex flex-col gap-3">
        <h2 className="text-lg font-semibold">Registered participants</h2>
        <form
          className="flex flex-wrap gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            setQuery(q.trim());
          }}
        >
          <input
            className={`${inputCls} min-w-[16rem] flex-1`}
            placeholder="Name, email, attendee code or enrollment number"
            value={q}
            onChange={(e) => setQ(e.target.value)}
          />
          <select className={`${inputCls} w-auto`} aria-label="Institute" value={institute} onChange={(e) => setInstitute(e.target.value)}>
            <option value="">All institutes</option>
            {institutes.map((i) => (
              <option key={i.id} value={i.id}>
                {i.short_name}
              </option>
            ))}
          </select>
          <select
            className={`${inputCls} w-auto`}
            aria-label="Status"
            value={status}
            onChange={(e) => setStatus(e.target.value as RegistrationStatus | "")}
          >
            <option value="">All statuses</option>
            {STATUSES.map((s) => (
              <option key={s} value={s}>
                {REG_STATUS_LABEL[s]}
              </option>
            ))}
          </select>
          <Button>Search</Button>
          {(query || institute || status) && (
            <Button
              type="button"
              variant="secondary"
              onClick={() => {
                setQ("");
                setQuery("");
                setInstitute("");
                setStatus("");
              }}
            >
              Clear
            </Button>
          )}
        </form>
        <p className="text-sm text-neutral-500">
          {loading && rows.length === 0 ? "Loading…" : `Showing ${rows.length}${hasMore ? "+" : ""} participant${rows.length === 1 ? "" : "s"}, sorted by name.`}
        </p>
        {rows.length > 0 ? table(rows) : !loading && <p className="text-sm text-neutral-500">No participants match.</p>}
        {hasMore && (
          <Button type="button" variant="secondary" className="self-start" disabled={loading} onClick={loadMore}>
            {loading ? "Loading…" : "Load more"}
          </Button>
        )}
      </section>
    </main>
  );
}
