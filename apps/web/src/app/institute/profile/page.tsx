"use client";
// Institute profile (INSTITUTES_AND_FOCAL_PERSONS.md §5.7): lost-and-found address and phone (printed on card
// backs) and email domains. Logo and colour changes go through the organizers.
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { API_URL } from "@/lib/api";
import { api, ApiError, tokens } from "@/lib/client";
import type { InstituteProfile } from "@/lib/types";
import { Button, ErrorBox, Field, inputCls } from "@/components/ui";
import { InstituteBand } from "@/components/student";

const auth = { focal: true };

export default function ProfilePage() {
  const router = useRouter();
  const [p, setP] = useState<InstituteProfile | null>(null);
  const [form, setForm] = useState({ address: "", phone: "", domains: "" });
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  useEffect(() => {
    api<InstituteProfile>("/focal/institute", { auth })
      .then((x) => {
        setP(x);
        setForm({ address: x.lost_found_address, phone: x.lost_found_phone, domains: x.email_domains.join(", ") });
      })
      .catch((e) => {
        if (e instanceof ApiError && (e.status === 401 || e.status === 403)) {
          tokens.setFocal(null);
          router.replace("/institute/login");
        } else setError("Could not load the profile.");
      });
  }, [router]);

  if (!p) return <main className="p-10">{error ? <ErrorBox message={error} /> : "Loading…"}</main>;
  const lines = form.address.split("\n").filter((l) => l.trim());
  return (
    <main className="mx-auto flex w-full max-w-2xl flex-1 flex-col gap-6 px-6 py-10">
      <Link href="/institute" className="text-sm text-green-800 underline">
        ← Dashboard
      </Link>
      <InstituteBand name={p.name} shortName={p.short_name} colour={p.colour_hex} logo={p.logo_url ? `${API_URL}${p.logo_url}` : null} />
      <h1 className="text-2xl font-semibold">Institute profile</h1>
      {p.approved_count > 0 && (
        <p className="rounded border border-amber-200 bg-amber-50 px-3 py-2 text-sm text-amber-900">
          {p.approved_count} card(s) are already approved. Address and phone changes only appear on cards issued or
          re-issued after you save; cards you have already printed keep the old details.
        </p>
      )}
      <ErrorBox message={error} />
      {saved && <p className="rounded border border-green-200 bg-green-50 px-3 py-2 text-sm text-green-900">Saved.</p>}
      <form
        className="flex flex-col gap-4"
        onSubmit={async (e) => {
          e.preventDefault();
          setError(null);
          setSaved(false);
          try {
            const x = await api<InstituteProfile>("/focal/institute", {
              auth,
              method: "PATCH",
              body: {
                lost_found_address: form.address,
                lost_found_phone: form.phone,
                email_domains: form.domains.split(/[\s,;]+/).map((d) => d.trim()).filter(Boolean),
              },
            });
            setP(x);
            setForm({ address: x.lost_found_address, phone: x.lost_found_phone, domains: x.email_domains.join(", ") });
            setSaved(true);
          } catch (err) {
            setError(err instanceof ApiError ? err.message : "Could not save.");
          }
        }}
      >
        <Field label="Lost and found address (printed on the back of every card)" hint={`${lines.length}/3 lines, up to 60 characters each.`}>
          <textarea className={inputCls} rows={3} required value={form.address} onChange={(e) => setForm({ ...form, address: e.target.value })} />
        </Field>
        <Field label="Office phone (printed on the card)">
          <input className={inputCls} required value={form.phone} onChange={(e) => setForm({ ...form, phone: e.target.value })} />
        </Field>
        <Field label="Institute email domains" hint="Comma separated, e.g. qau.edu.pk, stu.qau.edu.pk. Students using these (or their subdomains) are marked institutional.">
          <input className={inputCls} value={form.domains} onChange={(e) => setForm({ ...form, domains: e.target.value })} />
        </Field>
        <Button className="w-fit">Save</Button>
      </form>
      <p className="text-xs text-neutral-500">To change the logo, colour or institute name, contact the organizers.</p>
    </main>
  );
}
