"use client";
// "Register your institute" (docs/INSTITUTES_AND_FOCAL_PERSONS.md §2): email OTP, details, logo with colour
// swatches, focal person photo, submit. One application per verified email.
import { useCallback, useEffect, useState } from "react";
import { api, ApiError, imageUrl, tokens, upload } from "@/lib/client";
import { STATUS_LABEL, type Application, type ColourSuggestions } from "@/lib/types";
import { Button, CardStrip, DATA_NOTICE, ErrorBox, Field, inputCls, SwatchChip } from "@/components/ui";

type CatalogItem = { id: string; name: string; city: string | null; type: string };

const emptyForm = {
  institute: {
    catalog_id: null as string | null,
    name: "",
    short_name: "",
    short_code: "",
    type: "university",
    city: "",
    email_domains: "",
    lost_found_address: "",
    lost_found_phone: "",
  },
  focal: {
    title: "",
    full_name: "",
    designation: "",
    department: "",
    id_type: "cnic",
    id_number: "",
    mobile: "",
  },
  seats_requested: "",
  seats_request_reason: "",
};
type Form = typeof emptyForm;

function toPayload(f: Form) {
  return {
    institute: {
      ...f.institute,
      email_domains: f.institute.email_domains
        .split(/[\s,;]+/)
        .map((d) => d.trim())
        .filter(Boolean),
    },
    focal: {
      ...f.focal,
      title: f.focal.title || null,
      id_number: f.focal.id_number || null,
      mobile: f.focal.mobile || null,
    },
    seats_requested: f.seats_requested ? Number(f.seats_requested) : null,
    seats_request_reason: f.seats_request_reason || null,
  };
}

function fromApplication(a: Application): Form {
  return {
    institute: {
      catalog_id: null,
      name: a.institute.name,
      short_name: a.institute.short_name,
      short_code: a.institute.short_code,
      type: a.institute.type,
      city: a.institute.city,
      email_domains: a.institute.email_domains.join(", "),
      lost_found_address: a.institute.lost_found_address,
      lost_found_phone: a.institute.lost_found_phone,
    },
    focal: {
      title: a.focal.title ?? "",
      full_name: a.focal.full_name,
      designation: a.focal.designation,
      department: a.focal.department,
      id_type: a.focal.id_type,
      id_number: "", // never sent back; re-entered on edit
      mobile: "",
    },
    seats_requested: a.seats_requested?.toString() ?? "",
    seats_request_reason: a.seats_request_reason ?? "",
  };
}

const fetchMine = () => api<Application[]>("/institute-applications/mine", { auth: { application: true } });

export default function ApplyPage() {
  const [step, setStep] = useState<"email" | "otp" | "app">("email");
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [app, setApp] = useState<Application | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const showMine = useCallback((mine: Application[]) => {
    setApp(mine.find((a) => a.status !== "rejected") ?? mine[0] ?? null);
    setStep("app");
  }, []);
  const loadMine = useCallback(async () => showMine(await fetchMine()), [showMine]);

  useEffect(() => {
    if (!tokens.application()) return;
    fetchMine()
      .then(showMine)
      .catch(() => tokens.setApplication(null));
  }, [showMine]);

  async function run(fn: () => Promise<void>) {
    setBusy(true);
    setError(null);
    try {
      await fn();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Something went wrong. Please try again.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-6 px-6 py-12">
      <header>
        <h1 className="text-2xl font-semibold">Register your institute</h1>
        <p className="text-sm text-neutral-600">
          Greening the Capital Conference, 19–21 January 2027. Universities, colleges and research institutes each
          apply with one focal person. The organizers review applications, usually within 24 hours.
        </p>
      </header>
      <ErrorBox message={error} />

      {step === "email" && (
        <form
          className="flex flex-col gap-4"
          onSubmit={(e) => {
            e.preventDefault();
            run(async () => {
              await api("/institute-applications/otp/request", { body: { email } });
              setStep("otp");
            });
          }}
        >
          <Field label="Your email" hint="Official or personal. We send a 6-digit code to this address and it becomes your login.">
            <input className={inputCls} type="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
          </Field>
          <Button disabled={busy}>Send code</Button>
        </form>
      )}

      {step === "otp" && (
        <form
          className="flex flex-col gap-4"
          onSubmit={(e) => {
            e.preventDefault();
            run(async () => {
              const r = await api<{ application_token: string }>("/institute-applications/otp/verify", {
                body: { email, code },
              });
              tokens.setApplication(r.application_token);
              await loadMine();
            });
          }}
        >
          <Field label={`Code sent to ${email}`}>
            <input
              className={inputCls}
              inputMode="numeric"
              autoComplete="one-time-code"
              maxLength={6}
              required
              value={code}
              onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
            />
          </Field>
          <div className="flex gap-2">
            <Button disabled={busy || code.length !== 6}>Verify</Button>
            <Button type="button" variant="secondary" onClick={() => setStep("email")}>
              Change email
            </Button>
          </div>
        </form>
      )}

      {step === "app" &&
        (app && !["draft", "changes_requested"].includes(app.status) ? (
          <StatusView app={app} />
        ) : (
          <ApplicationForm app={app} onSaved={setApp} run={run} busy={busy} />
        ))}

      <p className="text-xs text-neutral-500">{DATA_NOTICE}</p>
    </main>
  );
}

function StatusView({ app }: { app: Application }) {
  return (
    <section className="flex flex-col gap-3 rounded border p-4">
      <h2 className="text-lg font-semibold">{app.institute.name}</h2>
      <p>
        Status: <strong>{STATUS_LABEL[app.status]}</strong>
      </p>
      {app.status === "applied" && <p className="text-sm">We will email you when the organizers have decided.</p>}
      {app.status === "approved" && (
        <div className="text-sm">
          <p>
            {app.seat_quota} student seats. Registration link for your students:{" "}
            <span className="font-mono">{app.join_link}</span> (code <span className="font-mono">{app.join_code}</span>)
          </p>
          <p>Check your email for the link to set your password.</p>
        </div>
      )}
      {app.review_note && <p className="text-sm">Note from the organizers: {app.review_note}</p>}
    </section>
  );
}

function ApplicationForm({
  app,
  onSaved,
  run,
  busy,
}: {
  app: Application | null;
  onSaved: (a: Application) => void;
  run: (fn: () => Promise<void>) => Promise<void>;
  busy: boolean;
}) {
  const [form, setForm] = useState<Form>(app ? fromApplication(app) : emptyForm);
  const [fields, setFields] = useState<Record<string, string>>({});
  const [catalog, setCatalog] = useState<CatalogItem[]>([]);
  const [logoUrl, setLogoUrl] = useState<string | null>(null);
  const [suggestions, setSuggestions] = useState<ColourSuggestions | null>(app?.colour_suggestions ?? null);
  const [chosen, setChosen] = useState<string | null>(app?.colour_suggestions?.applicant_choice ?? null);
  const [photoDone, setPhotoDone] = useState(app?.has_photo ?? false);
  const saved = Boolean(app);

  useEffect(() => {
    if (app?.has_logo) imageUrl(`/institute-applications/${app.id}/logo.png`, { application: true }).then(setLogoUrl);
  }, [app?.id, app?.has_logo]);

  useEffect(() => {
    const q = form.institute.name.trim();
    if (q.length < 3 || form.institute.catalog_id) return;
    const t = setTimeout(() => {
      api<CatalogItem[]>(`/institutes/catalog?q=${encodeURIComponent(q)}`)
        .then(setCatalog)
        .catch(() => setCatalog([]));
    }, 250);
    return () => clearTimeout(t);
  }, [form.institute.name, form.institute.catalog_id]);

  const setI = (k: keyof Form["institute"], v: string | null) =>
    setForm((f) => ({ ...f, institute: { ...f.institute, [k]: v } }));
  const setF = (k: keyof Form["focal"], v: string) => setForm((f) => ({ ...f, focal: { ...f.focal, [k]: v } }));
  const err = (k: string) => fields[k];

  async function save() {
    await run(async () => {
      setFields({});
      try {
        const body = toPayload(form);
        const a = saved
          ? await api<Application>(`/institute-applications/${app!.id}`, {
              method: "PUT",
              body,
              auth: { application: true },
            })
          : await api<Application>("/institute-applications", { body, auth: { application: true } });
        onSaved(a);
      } catch (e) {
        if (e instanceof ApiError) setFields(e.fields);
        throw e;
      }
    });
  }

  return (
    <div className="flex flex-col gap-8">
      {app?.status === "changes_requested" && app.review_note && (
        <p className="rounded border border-amber-300 bg-amber-50 px-3 py-2 text-sm">
          The organizers asked for changes: {app.review_note}
        </p>
      )}

      <section className="flex flex-col gap-4">
        <h2 className="text-lg font-semibold">1. Institute</h2>
        <div className="relative">
          <Field label="Full name" error={err("institute.name")} hint="Pick from the list, or type the full name.">
            <input
              className={inputCls}
              value={form.institute.name}
              onChange={(e) => {
                setI("catalog_id", null);
                setI("name", e.target.value);
              }}
            />
          </Field>
          {catalog.length > 0 && !form.institute.catalog_id && (
            <ul className="absolute z-10 mt-1 max-h-56 w-full overflow-auto rounded border bg-white text-sm shadow">
              {catalog.map((c) => (
                <li key={c.id}>
                  <button
                    type="button"
                    className="w-full px-3 py-2 text-left hover:bg-neutral-100"
                    onClick={() => {
                      setForm((f) => ({
                        ...f,
                        institute: { ...f.institute, catalog_id: c.id, name: c.name, city: c.city ?? "", type: c.type },
                      }));
                      setCatalog([]);
                    }}
                  >
                    {c.name} <span className="text-neutral-500">{c.city}</span>
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <Field label="Short name on card" error={err("institute.short_name")} hint="Up to 12 characters, e.g. QAU">
            <input className={inputCls} maxLength={12} value={form.institute.short_name} onChange={(e) => setI("short_name", e.target.value)} />
          </Field>
          <Field label="Short code" error={err("institute.short_code")} hint="2–6 letters/digits, used in card numbers">
            <input
              className={`${inputCls} uppercase`}
              maxLength={6}
              value={form.institute.short_code}
              onChange={(e) => setI("short_code", e.target.value.toUpperCase().replace(/[^A-Z0-9]/g, ""))}
            />
          </Field>
          <Field label="Type" error={err("institute.type")}>
            <select className={inputCls} value={form.institute.type} onChange={(e) => setI("type", e.target.value)}>
              <option value="university">University</option>
              <option value="college">College</option>
              <option value="research_institute">Research institute</option>
              <option value="other">Other</option>
            </select>
          </Field>
        </div>
        <Field label="City" error={err("institute.city")}>
          <input className={inputCls} value={form.institute.city} onChange={(e) => setI("city", e.target.value)} />
        </Field>
        <Field
          label="Student email domains (optional)"
          error={err("institute.email_domains")}
          hint="Students may use any email. Those at these domains, e.g. uni.edu.pk, stu.uni.edu.pk, are marked institutional for you."
        >
          <input className={inputCls} value={form.institute.email_domains} onChange={(e) => setI("email_domains", e.target.value)} />
        </Field>
      </section>

      <section className="flex flex-col gap-4">
        <h2 className="text-lg font-semibold">2. Lost and found (printed on the back of cards)</h2>
        <Field label="Address" error={err("institute.lost_found_address")} hint="Up to 3 short lines">
          <textarea
            className={inputCls}
            rows={3}
            value={form.institute.lost_found_address}
            onChange={(e) => setI("lost_found_address", e.target.value)}
          />
        </Field>
        <Field label="Office phone" error={err("institute.lost_found_phone")}>
          <input className={inputCls} value={form.institute.lost_found_phone} onChange={(e) => setI("lost_found_phone", e.target.value)} />
        </Field>
      </section>

      <section className="flex flex-col gap-4">
        <h2 className="text-lg font-semibold">3. Focal person</h2>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-4">
          <Field label="Title" error={err("focal.title")}>
            <input className={inputCls} placeholder="Dr." value={form.focal.title} onChange={(e) => setF("title", e.target.value)} />
          </Field>
          <div className="sm:col-span-3">
            <Field label="Full name" error={err("focal.full_name")}>
              <input className={inputCls} value={form.focal.full_name} onChange={(e) => setF("full_name", e.target.value)} />
            </Field>
          </div>
        </div>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Field label="Designation" error={err("focal.designation")}>
            <input className={inputCls} value={form.focal.designation} onChange={(e) => setF("designation", e.target.value)} />
          </Field>
          <Field label="Department" error={err("focal.department")}>
            <input className={inputCls} value={form.focal.department} onChange={(e) => setF("department", e.target.value)} />
          </Field>
          <Field label="ID type" error={err("focal.id_type")}>
            <select className={inputCls} value={form.focal.id_type} onChange={(e) => setF("id_type", e.target.value)}>
              <option value="cnic">CNIC</option>
              <option value="passport">Passport</option>
            </select>
          </Field>
          <Field
            label={form.focal.id_type === "cnic" ? "CNIC number" : "Passport number"}
            error={err("focal.id_number")}
            hint={saved ? "Saved and encrypted. Leave blank to keep it." : "Kept encrypted."}
          >
            <input className={inputCls} autoComplete="off" value={form.focal.id_number} onChange={(e) => setF("id_number", e.target.value)} />
          </Field>
          <Field label="Mobile" error={err("focal.mobile")} hint={saved ? `Saved number ends in ${app!.focal.mobile_last4}. Leave blank to keep it.` : undefined}>
            <input className={inputCls} type="tel" value={form.focal.mobile} onChange={(e) => setF("mobile", e.target.value)} />
          </Field>
        </div>
      </section>

      <section className="flex flex-col gap-4">
        <h2 className="text-lg font-semibold">4. Seats (optional)</h2>
        <p className="text-sm text-neutral-600">Each institute gets 50 student seats. Ask for more here if you need them.</p>
        <div className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <Field label="Seats you need" error={err("seats_requested")}>
            <input className={inputCls} type="number" min={1} value={form.seats_requested} onChange={(e) => setForm({ ...form, seats_requested: e.target.value })} />
          </Field>
          <div className="sm:col-span-2">
            <Field label="Reason" error={err("seats_request_reason")}>
              <input className={inputCls} value={form.seats_request_reason} onChange={(e) => setForm({ ...form, seats_request_reason: e.target.value })} />
            </Field>
          </div>
        </div>
      </section>

      <Button disabled={busy} onClick={save}>
        {saved ? "Save changes" : "Save and continue"}
      </Button>

      {saved && (
        <>
          <section className="flex flex-col gap-4">
            <h2 className="text-lg font-semibold">5. Logo and card colour</h2>
            <Field label="Logo" hint="PNG with a transparent background (at least 600 px), or SVG">
              <input
                type="file"
                accept="image/png,image/svg+xml"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (!file) return;
                  run(async () => {
                    const s = await upload<ColourSuggestions>(`/institute-applications/${app!.id}/logo`, file, {
                      application: true,
                    });
                    setSuggestions(s);
                    setChosen(s.recommended);
                    setLogoUrl(await imageUrl(`/institute-applications/${app!.id}/logo.png`, { application: true }));
                    onSaved({ ...app!, has_logo: true, colour_suggestions: s });
                  });
                }}
              />
            </Field>
            {suggestions?.warnings?.map((w) => (
              <p key={w} className="text-sm text-amber-800">
                {w}
              </p>
            ))}
            {logoUrl && (
              <div className="flex flex-wrap items-center gap-6">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={logoUrl} alt="Processed logo" className="h-32 w-32 rounded border bg-[repeating-conic-gradient(#eee_0_25%,#fff_0_50%)] bg-[length:16px_16px] object-contain" />
                {chosen && <CardStrip hex={chosen} shortName={form.institute.short_name} logoUrl={logoUrl} />}
              </div>
            )}
            {suggestions && (
              <div className="flex flex-col gap-2">
                <p className="text-sm">
                  Suggested card colours from your logo (darkened where needed so white text is readable). The
                  organizers confirm the final colour.
                </p>
                <div className="flex flex-wrap gap-2">
                  {suggestions.swatches.map((s) => (
                    <SwatchChip
                      key={s.hex}
                      hex={s.hex}
                      selected={chosen === s.hex}
                      onClick={() =>
                        run(async () => {
                          await api(`/institute-applications/${app!.id}/colour`, {
                            body: { colour_hex: s.hex },
                            auth: { application: true },
                          });
                          setChosen(s.hex);
                        })
                      }
                    />
                  ))}
                </div>
              </div>
            )}
          </section>

          <section className="flex flex-col gap-4">
            <h2 className="text-lg font-semibold">6. Your photo (for your own card)</h2>
            <Field label="Photo" hint="Passport-style, face clearly visible. JPEG or PNG.">
              <input
                type="file"
                accept="image/jpeg,image/png"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (!file) return;
                  run(async () => {
                    await upload(`/institute-applications/${app!.id}/photo`, file, { application: true });
                    setPhotoDone(true);
                  });
                }}
              />
            </Field>
            {photoDone && <p className="text-sm text-green-800">Photo received.</p>}
          </section>

          <Button
            disabled={busy || !suggestions || !photoDone}
            onClick={() =>
              run(async () => {
                onSaved(
                  await api<Application>(`/institute-applications/${app!.id}/submit`, {
                    body: {},
                    auth: { application: true },
                  }),
                );
              })
            }
          >
            Submit for approval
          </Button>
        </>
      )}
    </div>
  );
}
