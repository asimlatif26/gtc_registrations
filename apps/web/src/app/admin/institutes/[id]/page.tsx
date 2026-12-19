"use client";
// Admin: one application. Approve (seats, colour with contrast and ΔE warnings), reject, request changes;
// for approved institutes: seats, colour, institutional email rule, join code rotation.
import { useParams, useRouter } from "next/navigation";
import { Suspense, useCallback, useEffect, useState } from "react";
import { api, ApiError, imageUrl, tokens } from "@/lib/client";
import { STATUS_LABEL, type Application, type ColourCheck } from "@/lib/types";
import { Button, CardStrip, ErrorBox, Field, inputCls, SwatchChip } from "@/components/ui";

const auth = { admin: true };

type Detail = { app: Application; logo: string | null; photo: string | null };

async function fetchDetail(id: string): Promise<Detail> {
  const app = await api<Application>(`/admin/institute-applications/${id}`, { auth });
  const logo = app.has_logo ? await imageUrl(`/admin/institute-applications/${id}/logo.png`, auth) : null;
  const photo = app.has_photo ? await imageUrl(`/admin/institute-applications/${id}/photo.jpg`, auth) : null;
  return { app, logo, photo };
}

export default function AdminInstituteDetailPage() {
  return (
    <Suspense fallback={<main className="p-10">Loading…</main>}>
      <AdminInstituteDetail />
    </Suspense>
  );
}

function AdminInstituteDetail() {
  const { id } = useParams<{ id: string }>();
  const router = useRouter();
  const [app, setApp] = useState<Application | null>(null);
  const [logo, setLogo] = useState<string | null>(null);
  const [photo, setPhoto] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const apply = useCallback((d: Detail) => {
    setApp(d.app);
    setLogo(d.logo);
    setPhoto(d.photo);
  }, []);
  const load = useCallback(async () => apply(await fetchDetail(id)), [apply, id]);

  useEffect(() => {
    if (!tokens.admin()) return router.replace("/admin/login");
    fetchDetail(id)
      .then(apply)
      .catch((e) => (e instanceof ApiError && e.status === 401 ? router.replace("/admin/login") : setError(e.message)));
  }, [apply, id, router]);

  async function act(fn: () => Promise<unknown>, done: string) {
    setError(null);
    setNotice(null);
    try {
      await fn();
      setNotice(done);
      await load();
    } catch (e) {
      setError(e instanceof ApiError ? `${e.message}${e.fields.colour_hex ? ` Suggested: ${e.fields.colour_hex}` : ""}` : "Failed.");
    }
  }

  if (!app) return <main className="p-10">{error ?? "Loading…"}</main>;
  const i = app.institute;

  return (
    <main className="mx-auto flex w-full max-w-5xl flex-1 flex-col gap-6 px-6 py-10">
      <div>
        <button className="text-sm underline" onClick={() => router.push("/admin/institutes")}>
          ← All institutes
        </button>
        <h1 className="mt-2 text-2xl font-semibold">{i.name}</h1>
        <p className="text-sm">
          Status: <strong>{STATUS_LABEL[app.status]}</strong>
        </p>
      </div>
      <ErrorBox message={error} />
      {notice && <p className="rounded border border-green-200 bg-green-50 px-3 py-2 text-sm">{notice}</p>}

      <div className="grid grid-cols-1 gap-6 md:grid-cols-2">
        <section className="flex flex-col gap-1 rounded border p-4 text-sm">
          <h2 className="mb-2 font-semibold">Institute</h2>
          <p>
            Short name <strong>{i.short_name}</strong> · code <span className="font-mono">{i.short_code}</span> · {i.type} · {i.city}
          </p>
          <p>Email domains: {i.email_domains.join(", ") || "none"}</p>
          <p className="whitespace-pre-line">Lost and found: {i.lost_found_address}</p>
          <p>Phone: {i.lost_found_phone}</p>
          <p>
            Seats requested: {app.seats_requested ?? "default"} {app.seats_request_reason && `(${app.seats_request_reason})`}
          </p>
        </section>
        <section className="flex gap-4 rounded border p-4 text-sm">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          {photo && <img src={photo} alt="Focal person" className="h-32 w-26 rounded object-cover" />}
          <div className="flex flex-col gap-1">
            <h2 className="mb-2 font-semibold">Focal person</h2>
            <p>
              {app.focal.title} {app.focal.full_name}
            </p>
            <p>
              {app.focal.designation}, {app.focal.department}
            </p>
            <p>{app.focal.official_email}</p>
            <p>
              {app.focal.id_type.toUpperCase()} {app.focal.id_masked}
            </p>
          </div>
        </section>
      </div>

      {logo && (
        <section className="flex items-center gap-4">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={logo} alt="Logo" className="h-28 w-28 rounded border object-contain" />
        </section>
      )}

      {app.status === "applied" && <ApproveForm app={app} logo={logo} act={act} />}
      {(app.status === "applied" || app.status === "changes_requested") && <ReasonActions app={app} act={act} />}
      {app.status === "approved" && <ApprovedControls app={app} logo={logo} act={act} />}

      {app.history && (
        <section className="text-xs text-neutral-500">
          <h2 className="mb-1 font-semibold">History</h2>
          <ul>
            {app.history
              .filter((h) => !h.action.endsWith(".view"))
              .map((h, n) => (
                <li key={n}>
                  {new Date(h.at).toLocaleString("en-PK", { timeZone: "Asia/Karachi" })} · {h.action}
                </li>
              ))}
          </ul>
        </section>
      )}
    </main>
  );
}

type Act = (fn: () => Promise<unknown>, done: string) => Promise<void>;

function ColourPicker({
  app,
  logo,
  value,
  onChange,
}: {
  app: Application;
  logo: string | null;
  value: string;
  onChange: (hex: string) => void;
}) {
  const [check, setCheck] = useState<ColourCheck | null>(null);
  useEffect(() => {
    if (!/^#[0-9A-Fa-f]{6}$/.test(value)) return;
    const t = setTimeout(() => {
      api<ColourCheck>("/admin/colour-check", { body: { colour_hex: value, exclude_event_institute_id: app.id }, auth })
        .then(setCheck)
        .catch(() => setCheck(null));
    }, 200);
    return () => clearTimeout(t);
  }, [value, app.id]);
  const s = app.colour_suggestions;
  return (
    <div className="flex flex-col gap-3">
      {s && (
        <div className="flex flex-wrap gap-2">
          {s.swatches.map((w) => (
            <SwatchChip
              key={w.hex}
              hex={w.hex}
              label={`${w.hex}${s.applicant_choice === w.hex ? " (their pick)" : ""}`}
              selected={value.toUpperCase() === w.hex}
              onClick={() => onChange(w.hex)}
            />
          ))}
        </div>
      )}
      <div className="flex items-center gap-3">
        <input type="color" value={value} onChange={(e) => onChange(e.target.value.toUpperCase())} />
        <input className={`${inputCls} w-28 font-mono`} value={value} onChange={(e) => onChange(e.target.value)} />
        <CardStrip hex={value} shortName={app.institute.short_name} logoUrl={logo} />
      </div>
      {check && (
        <div className="text-sm">
          <p className={check.passes_contrast ? "text-green-800" : "text-red-700"}>
            White text contrast {check.contrast_white}:1 {check.passes_contrast ? "(OK)" : "(below 4.5:1)"}
            {check.suggested_fix && (
              <button type="button" className="ml-2 underline" onClick={() => onChange(check.suggested_fix!)}>
                Use {check.suggested_fix}
              </button>
            )}
          </p>
          {check.similar_to.map((x) => (
            <p key={x.institute} className="flex items-center gap-2 text-amber-800">
              <span className="inline-block h-3 w-3 rounded" style={{ background: x.hex }} /> Similar to {x.institute} (ΔE{" "}
              {x.delta_e}). The logo and short name still tell them apart.
            </p>
          ))}
        </div>
      )}
    </div>
  );
}

function ApproveForm({ app, logo, act }: { app: Application; logo: string | null; act: Act }) {
  const s = app.colour_suggestions;
  const [colour, setColour] = useState(s?.applicant_choice ?? s?.recommended ?? "#1F5F3A");
  const [quota, setQuota] = useState(50);
  const [note, setNote] = useState("");
  return (
    <section className="flex flex-col gap-4 rounded border border-green-300 p-4">
      <h2 className="font-semibold">Approve</h2>
      <Field label="Student seats" hint="Default 50; can be changed later.">
        <input className={`${inputCls} w-28`} type="number" min={0} value={quota} onChange={(e) => setQuota(Number(e.target.value))} />
      </Field>
      <Field label="Card colour">
        <ColourPicker app={app} logo={logo} value={colour} onChange={setColour} />
      </Field>
      <Field label="Note to the focal person (optional)">
        <input className={inputCls} value={note} onChange={(e) => setNote(e.target.value)} />
      </Field>
      <Button
        onClick={() =>
          act(
            () =>
              api(`/admin/institute-applications/${app.id}/approve`, {
                body: { seat_quota: quota, colour_hex: colour, note: note || null },
                auth,
              }),
            "Approved. The focal person has been emailed their login link and the registration link.",
          )
        }
      >
        Approve with {quota} seats
      </Button>
    </section>
  );
}

function ReasonActions({ app, act }: { app: Application; act: Act }) {
  const [reason, setReason] = useState("");
  return (
    <section className="flex flex-col gap-3 rounded border p-4">
      <Field label="Reason (sent to the applicant)">
        <textarea className={inputCls} rows={2} value={reason} onChange={(e) => setReason(e.target.value)} />
      </Field>
      <div className="flex gap-2">
        {app.status === "applied" && (
          <Button
            variant="secondary"
            disabled={reason.trim().length < 3}
            onClick={() =>
              act(
                () => api(`/admin/institute-applications/${app.id}/request-changes`, { body: { reason }, auth }),
                "Sent back for changes.",
              )
            }
          >
            Request changes
          </Button>
        )}
        <Button
          variant="danger"
          disabled={reason.trim().length < 3}
          onClick={() =>
            act(() => api(`/admin/institute-applications/${app.id}/reject`, { body: { reason }, auth }), "Rejected.")
          }
        >
          Reject
        </Button>
      </div>
    </section>
  );
}

function ApprovedControls({ app, logo, act }: { app: Application; logo: string | null; act: Act }) {
  const [quota, setQuota] = useState(app.seat_quota);
  const [colour, setColour] = useState(app.institute.colour_hex ?? "#1F5F3A");
  return (
    <section className="flex flex-col gap-5 rounded border p-4">
      <div className="text-sm">
        Registration link: <span className="font-mono">{app.join_link}</span>
        <Button
          variant="secondary"
          className="ml-3"
          onClick={() => {
            if (window.confirm("Make a new join code? The old link stops working immediately."))
              act(() => api(`/admin/institutes/${app.id}/join-code/rotate`, { body: {}, auth }), "New join code issued.");
          }}
        >
          New join code
        </Button>
      </div>
      <div className="flex items-end gap-3">
        <Field label="Student seats">
          <input className={`${inputCls} w-28`} type="number" min={0} value={quota} onChange={(e) => setQuota(Number(e.target.value))} />
        </Field>
        <Button
          variant="secondary"
          onClick={() =>
            act(() => api(`/admin/institutes/${app.id}/seats`, { method: "PATCH", body: { seat_quota: quota }, auth }), "Seats updated.")
          }
        >
          Save seats
        </Button>
      </div>
      <Field label="Card colour" hint="Already issued cards keep their colour; only new and re-issued cards change.">
        <ColourPicker app={app} logo={logo} value={colour} onChange={setColour} />
      </Field>
      <div>
        <Button
          variant="secondary"
          onClick={() =>
            act(() => api(`/admin/institutes/${app.id}/colour`, { method: "PATCH", body: { colour_hex: colour }, auth }), "Colour saved.")
          }
        >
          Save colour
        </Button>
      </div>
      <label className="flex items-center gap-2 text-sm">
        <input
          type="checkbox"
          checked={app.institute.require_institutional_email}
          onChange={(e) =>
            act(
              () =>
                api(`/admin/institutes/${app.id}/email-rule`, {
                  method: "PATCH",
                  body: { require_institutional_email: e.target.checked },
                  auth,
                }),
              "Email rule updated.",
            )
          }
        />
        Strict: only accept student emails at {app.institute.email_domains.join(", ") || "the listed domains"} (off = any email)
      </label>
    </section>
  );
}
