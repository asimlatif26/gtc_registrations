"use client";
// Printable A4 poster with the registration link and its QR code (INSTITUTES_AND_FOCAL_PERSONS.md §5.1).
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { API_URL } from "@/lib/api";
import { api, ApiError, imageUrl, tokens } from "@/lib/client";
import type { FocalOverview, InstituteProfile } from "@/lib/types";
import { Button, ErrorBox } from "@/components/ui";

const auth = { focal: true };

export default function PosterPage() {
  const router = useRouter();
  const [ov, setOv] = useState<FocalOverview | null>(null);
  const [p, setP] = useState<InstituteProfile | null>(null);
  const [qr, setQr] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let url: string | null = null;
    Promise.all([
      api<FocalOverview>("/focal/overview", { auth }),
      api<InstituteProfile>("/focal/institute", { auth }),
      imageUrl("/focal/poster-qr.svg", auth),
    ])
      .then(([o, prof, q]) => {
        url = q;
        setOv(o);
        setP(prof);
        setQr(q);
      })
      .catch((e) => {
        if (e instanceof ApiError && (e.status === 401 || e.status === 403)) {
          tokens.setFocal(null);
          router.replace("/institute/login");
        } else setError("Could not load the poster.");
      });
    return () => {
      if (url) URL.revokeObjectURL(url);
    };
  }, [router]);

  if (!ov || !p || !qr) return <main className="p-10">{error ? <ErrorBox message={error} /> : "Loading…"}</main>;
  const colour = p.colour_hex ?? "#1F5F3A";
  const closes = ov.approval_closes_at
    ? new Date(ov.approval_closes_at).toLocaleDateString("en-GB", { timeZone: "Asia/Karachi", day: "numeric", month: "long", year: "numeric" })
    : "10 January 2027";
  return (
    <main className="flex flex-1 flex-col items-center gap-4 bg-neutral-100 py-6 print:bg-white print:py-0">
      <style>{`@page { size: A4; margin: 0; } @media print { body { -webkit-print-color-adjust: exact; print-color-adjust: exact; } }`}</style>
      <div className="flex gap-2 print:hidden">
        <Link href="/institute" className="rounded border bg-white px-4 py-2 text-sm">
          ← Dashboard
        </Link>
        <Button onClick={() => window.print()}>Print poster</Button>
      </div>
      <article
        className="flex flex-col bg-white shadow print:shadow-none"
        style={{ width: "210mm", height: "297mm", padding: "16mm", boxSizing: "border-box" }}
      >
        <header className="flex items-center gap-5 rounded-lg px-6 py-5 text-white" style={{ background: colour }}>
          {p.logo_url && (
            // eslint-disable-next-line @next/next/no-img-element
            <img src={`${API_URL}${p.logo_url}`} alt="" className="h-24 w-24 rounded-md bg-white object-contain p-1.5" />
          )}
          <div>
            <p className="text-5xl font-extrabold tracking-wide">{p.short_name}</p>
            <p className="text-lg opacity-95">{p.name}</p>
          </div>
        </header>
        <section className="mt-8 text-center">
          <p className="text-xl font-semibold uppercase tracking-widest text-neutral-600">Student registration</p>
          <h1 className="mt-1 text-4xl font-extrabold" style={{ color: colour }}>
            Greening the Capital Conference
          </h1>
          <p className="text-lg">Botanical Sciences and Allied Disciplines</p>
          <p className="mt-1 text-lg font-medium">19–21 January 2027 · Gandhara Citizen Club, F-9 Park, Islamabad</p>
        </section>
        <section className="mt-8 flex flex-1 flex-col items-center">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={qr} alt="QR code for the registration link" style={{ width: "95mm", height: "95mm" }} />
          <p className="mt-3 font-mono text-lg">{ov.join_link}</p>
          <p className="text-base">
            or go to the conference site and enter join code <b className="font-mono text-xl">{ov.join_code}</b>
          </p>
        </section>
        <section className="mt-6 grid grid-cols-4 gap-3 text-center text-sm">
          {[
            ["1", "Scan the code"],
            ["2", "Verify your email (any email works)"],
            ["3", "Add your photo and student ID card"],
            ["4", "Collect your printed card once approved"],
          ].map(([n, t]) => (
            <div key={n} className="rounded-lg border p-3">
              <p className="text-2xl font-bold" style={{ color: colour }}>
                {n}
              </p>
              <p>{t}</p>
            </div>
          ))}
        </section>
        <footer className="mt-6 text-center text-base">
          Register by <b>{closes}</b>. Seats are limited and approved by your focal person.
        </footer>
      </article>
    </main>
  );
}
