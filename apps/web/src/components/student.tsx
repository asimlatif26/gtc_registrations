"use client";
// Student registration building blocks (docs/INSTITUTES_AND_FOCAL_PERSONS.md §4): email code sign-in,
// the registration form, and the photo + student ID card uploads. Used by /join/[code] and /me.
import { useEffect, useState } from "react";
import { api, ApiError, imageUrl, tokens, upload } from "@/lib/client";
import { EVENT_DAYS, type MyRegistration } from "@/lib/types";
import { Button, ErrorBox, Field, inputCls } from "@/components/ui";

const auth = { registrant: true };

/** Two steps: email -> 6-digit code. Stores the registrant token on success. */
export function EmailCodeSignIn({
  joinCode,
  hint,
  onSignedIn,
}: {
  joinCode?: string;
  hint?: string;
  onSignedIn: (email: string) => void;
}) {
  const [email, setEmail] = useState("");
  const [code, setCode] = useState("");
  const [sent, setSent] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function send(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await api("/registrations/otp/request", { body: { email, join_code: joinCode ?? null } });
      setSent(true);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not send the code.");
    } finally {
      setBusy(false);
    }
  }

  async function verify(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const r = await api<{ registrant_token: string }>("/registrations/otp/verify", { body: { email, code } });
      tokens.setRegistrant(r.registrant_token);
      onSignedIn(email);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not check the code.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-4">
      <ErrorBox message={error} />
      {!sent ? (
        <form className="flex flex-col gap-4" onSubmit={send}>
          <Field label="Your email" hint={hint}>
            <input
              className={inputCls}
              type="email"
              required
              autoComplete="email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
            />
          </Field>
          <Button disabled={busy}>{busy ? "Sending…" : "Send me a code"}</Button>
        </form>
      ) : (
        <form className="flex flex-col gap-4" onSubmit={verify}>
          <p className="text-sm">
            If <b>{email}</b> can sign in here, a 6-digit code is on its way. It expires in 10 minutes.
          </p>
          <Field label="Code">
            <input
              className={`${inputCls} font-mono tracking-widest`}
              inputMode="numeric"
              autoComplete="one-time-code"
              pattern="\d{6}"
              maxLength={6}
              required
              value={code}
              onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
            />
          </Field>
          <div className="flex gap-2">
            <Button disabled={busy}>{busy ? "Checking…" : "Continue"}</Button>
            <Button type="button" variant="secondary" onClick={() => setSent(false)}>
              Use a different email
            </Button>
          </div>
        </form>
      )}
    </div>
  );
}

export type StudentFormValues = {
  title: string;
  full_name: string;
  card_name: string;
  gender: string;
  nationality: string;
  city: string;
  id_type: string;
  id_number: string;
  mobile: string;
  enrollment_no: string;
  department: string;
  programme: string;
  semester: string;
  days: number[];
};

export const emptyStudentForm: StudentFormValues = {
  title: "",
  full_name: "",
  card_name: "",
  gender: "",
  nationality: "Pakistani",
  city: "",
  id_type: "cnic",
  id_number: "",
  mobile: "",
  enrollment_no: "",
  department: "",
  programme: "",
  semester: "",
  days: [1, 2, 3],
};

export function formFromRegistration(r: MyRegistration): StudentFormValues {
  return {
    title: r.title ?? "",
    full_name: r.full_name,
    card_name: r.card_name ?? "",
    gender: r.gender ?? "",
    nationality: r.nationality ?? "Pakistani",
    city: r.city ?? "",
    id_type: r.id_type,
    id_number: "", // never sent back; blank keeps the stored number
    mobile: "",
    enrollment_no: r.enrollment_no ?? "",
    department: r.department ?? "",
    programme: r.programme ?? "",
    semester: r.semester ?? "",
    days: r.days,
  };
}

export function toPayload(f: StudentFormValues) {
  return {
    ...f,
    title: f.title || null,
    card_name: f.card_name || null,
    id_number: f.id_number || null,
    mobile: f.mobile || null,
  };
}

/** The registration form. `editing` = an existing registration: ID number and mobile may be left blank. */
export function StudentForm({
  initial,
  editing,
  submitLabel,
  onSubmit,
}: {
  initial: StudentFormValues;
  editing: boolean;
  submitLabel: string;
  onSubmit: (v: StudentFormValues) => Promise<void>;
}) {
  const [f, setF] = useState(initial);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [fields, setFields] = useState<Record<string, string>>({});
  const set = (k: keyof StudentFormValues) => (e: React.ChangeEvent<HTMLInputElement | HTMLSelectElement>) =>
    setF({ ...f, [k]: e.target.value });
  const err = (k: string) => (fields[k] ? FIELD_MSG[fields[k]] ?? "Please check this field." : undefined);

  return (
    <form
      className="flex flex-col gap-4"
      onSubmit={async (e) => {
        e.preventDefault();
        setError(null);
        setFields({});
        setBusy(true);
        try {
          await onSubmit(f);
        } catch (e2) {
          if (e2 instanceof ApiError) {
            setError(e2.message);
            setFields(e2.fields);
          } else setError("Something went wrong. Please try again.");
        } finally {
          setBusy(false);
        }
      }}
    >
      <ErrorBox message={error} />
      <fieldset className="grid gap-4 sm:grid-cols-[6rem_1fr]">
        <Field label="Title">
          <input className={inputCls} placeholder="Ms." value={f.title} onChange={set("title")} />
        </Field>
        <Field label="Full name (as on your ID)" error={err("full_name")}>
          <input className={inputCls} required minLength={3} value={f.full_name} onChange={set("full_name")} />
        </Field>
      </fieldset>
      <Field label="Name on card (optional)" hint="A shorter version if your full name is long. Up to 40 characters.">
        <input className={inputCls} maxLength={40} value={f.card_name} onChange={set("card_name")} />
      </Field>
      <div className="grid gap-4 sm:grid-cols-3">
        <Field label="Gender">
          <select className={inputCls} required value={f.gender} onChange={set("gender")}>
            <option value="">Choose…</option>
            <option value="female">Female</option>
            <option value="male">Male</option>
            <option value="other">Other</option>
          </select>
        </Field>
        <Field label="Nationality">
          <input className={inputCls} required value={f.nationality} onChange={set("nationality")} />
        </Field>
        <Field label="City">
          <input className={inputCls} required value={f.city} onChange={set("city")} />
        </Field>
      </div>
      <div className="grid gap-4 sm:grid-cols-[10rem_1fr]">
        <Field label="ID type">
          <select className={inputCls} value={f.id_type} onChange={set("id_type")}>
            <option value="cnic">CNIC</option>
            <option value="bform">B-Form (under 18)</option>
            <option value="passport">Passport</option>
          </select>
        </Field>
        <Field
          label={f.id_type === "passport" ? "Passport number" : "13-digit number"}
          error={err("id_number")}
          hint={editing ? "Leave blank to keep the number you gave before." : "Only the last 4 digits are shown to your focal person."}
        >
          <input
            className={inputCls}
            required={!editing}
            autoComplete="off"
            placeholder={editing ? "unchanged" : f.id_type === "passport" ? "AB1234567" : "12345-1234567-1"}
            value={f.id_number}
            onChange={set("id_number")}
          />
        </Field>
      </div>
      <Field label="Mobile" error={err("mobile")} hint={editing ? "Leave blank to keep your number." : undefined}>
        <input
          className={inputCls}
          type="tel"
          required={!editing}
          autoComplete="tel"
          placeholder={editing ? "unchanged" : "0300 1234567"}
          value={f.mobile}
          onChange={set("mobile")}
        />
      </Field>
      <h2 className="mt-2 font-semibold">Studies</h2>
      <Field label="Enrollment / registration number" error={err("enrollment_no")}>
        <input className={inputCls} required value={f.enrollment_no} onChange={set("enrollment_no")} />
      </Field>
      <div className="grid gap-4 sm:grid-cols-[1fr_1fr_8rem]">
        <Field label="Department">
          <input className={inputCls} required placeholder="Botany" value={f.department} onChange={set("department")} />
        </Field>
        <Field label="Programme">
          <input className={inputCls} required placeholder="BS Botany" value={f.programme} onChange={set("programme")} />
        </Field>
        <Field label="Semester / year">
          <input className={inputCls} required placeholder="6" value={f.semester} onChange={set("semester")} />
        </Field>
      </div>
      <fieldset className="flex flex-col gap-2 text-sm">
        <legend className="mb-1 font-medium">Days you will attend</legend>
        <div className="flex flex-wrap gap-4">
          {EVENT_DAYS.map((d) => (
            <label key={d.n} className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={f.days.includes(d.n)}
                onChange={(e) =>
                  setF({
                    ...f,
                    days: e.target.checked ? [...f.days, d.n].sort() : f.days.filter((x) => x !== d.n),
                  })
                }
              />
              {d.label}
            </label>
          ))}
        </div>
        {err("days") && <span className="text-xs text-red-700">{err("days")}</span>}
      </fieldset>
      <Button disabled={busy || f.days.length === 0}>{busy ? "Saving…" : submitLabel}</Button>
    </form>
  );
}

const FIELD_MSG: Record<string, string> = {
  duplicate: "This is already registered.",
  invalid: "This doesn't look right.",
  required: "Required.",
  domain: "This email isn't accepted for your institute.",
};

/** Photo + student ID card, each previewed from the API (never from a public URL). */
export function Uploads({ reg, onChange }: { reg: MyRegistration; onChange: () => void }) {
  return (
    <div className="grid gap-6 sm:grid-cols-2">
      <UploadBox
        title="Your photo"
        hint="Recent, facing the camera, plain light background, no sunglasses or caps. JPEG or PNG."
        has={reg.has_photo}
        disabled={!reg.editable}
        path="/me/photo"
        preview="/me/photo.jpg"
        aspect="aspect-[4/5] w-40"
        onChange={onChange}
      />
      <UploadBox
        title="Student ID card (front)"
        hint="A clear photo of the front of your student ID card. JPEG or PNG, up to 5 MB. Only your focal person sees it."
        has={reg.has_student_card}
        disabled={!reg.editable}
        path="/me/student-card"
        preview="/me/student-card.jpg"
        aspect="aspect-[1.6] w-64"
        onChange={onChange}
      />
    </div>
  );
}

function UploadBox({
  title,
  hint,
  has,
  disabled,
  path,
  preview,
  aspect,
  onChange,
}: {
  title: string;
  hint: string;
  has: boolean;
  disabled: boolean;
  path: string;
  preview: string;
  aspect: string;
  onChange: () => void;
}) {
  const [url, setUrl] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    if (!has) return;
    let revoked = false;
    let u: string | null = null;
    imageUrl(preview, auth)
      .then((x) => {
        u = x;
        if (!revoked) setUrl(x);
      })
      .catch(() => {});
    return () => {
      revoked = true;
      if (u) URL.revokeObjectURL(u);
    };
  }, [has, preview, version]);

  return (
    <div className="flex flex-col gap-2 text-sm">
      <span className="font-medium">
        {title} {has ? <span className="text-green-800">✓</span> : <span className="text-red-700">required</span>}
      </span>
      <div className={`${aspect} flex items-center justify-center overflow-hidden rounded border bg-neutral-50`}>
        {url ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img src={url} alt={title} className="h-full w-full object-cover" />
        ) : (
          <span className="px-2 text-center text-xs text-neutral-500">No file yet</span>
        )}
      </div>
      <span className="text-xs text-neutral-500">{hint}</span>
      <ErrorBox message={error} />
      {!disabled && (
        <label className="w-fit cursor-pointer rounded border border-neutral-300 bg-white px-3 py-1.5 text-sm hover:bg-neutral-50">
          {busy ? "Uploading…" : has ? "Replace" : "Choose file"}
          <input
            type="file"
            accept="image/jpeg,image/png"
            className="sr-only"
            disabled={busy}
            onChange={async (e) => {
              const file = e.target.files?.[0];
              e.target.value = "";
              if (!file) return;
              setError(null);
              setBusy(true);
              try {
                await upload(path, file, auth);
                setVersion((v) => v + 1);
                onChange();
              } catch (err) {
                setError(err instanceof ApiError ? err.message : "Upload failed.");
              } finally {
                setBusy(false);
              }
            }}
          />
        </label>
      )}
    </div>
  );
}

export function InstituteBand({ name, shortName, colour, logo }: { name: string; shortName: string; colour: string | null; logo: string | null }) {
  return (
    <div className="flex items-center gap-3 rounded-lg px-4 py-3 text-white" style={{ background: colour ?? "#1F5F3A" }}>
      {logo && (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={logo} alt="" className="h-12 w-12 rounded bg-white object-contain p-1" />
      )}
      <div className="flex flex-col">
        <span className="text-lg font-bold tracking-wide">{shortName}</span>
        <span className="text-xs opacity-90">{name}</span>
      </div>
    </div>
  );
}
