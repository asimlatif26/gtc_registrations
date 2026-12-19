"use client";
// Print cards (CARD_DESIGN.md §7, INSTITUTES_AND_FOCAL_PERSONS.md §7): pick a layout and which cards, the server
// renders the file, then download. Only printed cards are accepted at the gate (K3).
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, ApiError, download, tokens } from "@/lib/client";
import type { CardStatus, PrintJob } from "@/lib/types";
import { Button, ErrorBox } from "@/components/ui";

const auth = { focal: true };

const LAYOUTS = [
  { v: "a4_9up_duplex", label: "A4, 9 cards per sheet, double-sided", hint: "Best for most office printers. Print double-sided, flip on long edge." },
  { v: "a4_9up_fronts", label: "A4, fronts only", hint: "For printers without double-sided printing: print fronts, put the sheets back in, then print backs." },
  { v: "a4_9up_backs", label: "A4, backs only", hint: "Second pass of the manual method." },
  { v: "cr80_single", label: "Single cards (PVC card printer)", hint: "One card per page, 54 × 85.6 mm." },
  { v: "png_zip", label: "PNG images (ZIP)", hint: "300 DPI images of each side, for a print shop." },
  { v: "jpeg_zip", label: "JPEG images (ZIP)", hint: "300 DPI JPEGs of each side (smaller files), for a print shop." },
];
const SELECTIONS = [
  { v: "new", label: "New cards (not printed yet)" },
  { v: "all", label: "All approved students" },
  { v: "reissued", label: "Re-issued cards only" },
];

export default function PrintPage() {
  const router = useRouter();
  const [status, setStatus] = useState<CardStatus | null>(null);
  const [jobs, setJobs] = useState<PrintJob[]>([]);
  const [layout, setLayout] = useState("a4_9up_duplex");
  const [selection, setSelection] = useState("new");
  const [sort, setSort] = useState("name");
  const [gutter, setGutter] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    const fail = (e: unknown) => {
      if (e instanceof ApiError && (e.status === 401 || e.status === 403)) {
        tokens.setFocal(null);
        router.replace("/institute/login");
      } else setError("Could not load.");
    };
    api<CardStatus>("/focal/cards/status", { auth }).then(setStatus).catch(fail);
    api<PrintJob[]>("/focal/print-jobs", { auth }).then(setJobs).catch(fail);
  }, [router, version]);

  // Poll while a job is being prepared.
  const working = jobs.some((j) => j.status === "queued" || j.status === "running");
  useEffect(() => {
    if (!working) return;
    const t = setInterval(() => setVersion((v) => v + 1), 2000);
    return () => clearInterval(t);
  }, [working]);

  async function create(body: Record<string, unknown>) {
    setError(null);
    setBusy(true);
    try {
      await api("/focal/print-jobs", { auth, body });
      setVersion((v) => v + 1);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not start.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto flex w-full max-w-4xl flex-1 flex-col gap-6 px-6 py-10">
      <Link href="/institute" className="text-sm text-green-800 underline">
        ← Dashboard
      </Link>
      <h1 className="text-2xl font-semibold">Print cards</h1>
      {status && (
        <div className="grid grid-cols-3 gap-3 text-center">
          {[
            ["Approved", status.approved],
            ["Printed", status.printed],
            ["Handed over", status.handed_over],
          ].map(([l, n]) => (
            <div key={l} className="rounded-lg border p-3">
              <p className="text-2xl font-semibold tabular-nums">{n}</p>
              <p className="text-sm text-neutral-600">{l}</p>
            </div>
          ))}
        </div>
      )}
      <ErrorBox message={error} />

      <section className="flex flex-col gap-4 rounded-lg border p-4">
        <h2 className="font-semibold">1. First time on this printer? Test alignment</h2>
        <p className="text-sm text-neutral-600">
          Print the test page double-sided on the paper you will use, hold it to the light: each number on the back
          should sit behind the same number on the front.
        </p>
        <Button className="w-fit" variant="secondary" disabled={busy} onClick={() => create({ layout: "alignment", gutter_mm: gutter })}>
          Make alignment test page
        </Button>
      </section>

      <section className="flex flex-col gap-4 rounded-lg border p-4">
        <h2 className="font-semibold">2. Make the card file</h2>
        <fieldset className="flex flex-col gap-2 text-sm">
          <legend className="mb-1 font-medium">Layout</legend>
          {LAYOUTS.map((l) => (
            <label key={l.v} className="flex items-start gap-2">
              <input type="radio" name="layout" className="mt-1" checked={layout === l.v} onChange={() => setLayout(l.v)} />
              <span>
                {l.label}
                <span className="block text-xs text-neutral-500">{l.hint}</span>
              </span>
            </label>
          ))}
        </fieldset>
        <div className="grid gap-4 sm:grid-cols-3">
          <label className="flex flex-col gap-1 text-sm">
            <span className="font-medium">Which cards</span>
            <select className="rounded border px-2 py-2" value={selection} onChange={(e) => setSelection(e.target.value)}>
              {SELECTIONS.map((s) => (
                <option key={s.v} value={s.v}>
                  {s.label}
                </option>
              ))}
            </select>
          </label>
          <label className="flex flex-col gap-1 text-sm">
            <span className="font-medium">Order</span>
            <select className="rounded border px-2 py-2" value={sort} onChange={(e) => setSort(e.target.value)}>
              <option value="name">By name</option>
              <option value="department">By department, then name</option>
            </select>
          </label>
          <label className="flex flex-col gap-1 text-sm">
            <span className="font-medium">Cutting</span>
            <select className="rounded border px-2 py-2" value={gutter} onChange={(e) => setGutter(Number(e.target.value))}>
              <option value={0}>Paper cutter (no gaps)</option>
              <option value={3}>Scissors (3 mm gaps)</option>
            </select>
          </label>
        </div>
        <p className="text-xs text-neutral-500">
          Use 250–300 gsm matte card, or 120 gsm paper in a badge holder. Colours may look slightly different on your printer.
        </p>
        <Button className="w-fit" disabled={busy} onClick={() => create({ layout, selection, sort, gutter_mm: gutter })}>
          Make file
        </Button>
      </section>

      <section className="flex flex-col gap-2">
        <h2 className="font-semibold">Files</h2>
        {jobs.length === 0 && <p className="text-sm text-neutral-500">No files yet.</p>}
        <ul className="divide-y rounded-lg border">
          {jobs.map((j) => (
            <li key={j.id} className="flex flex-wrap items-center gap-3 p-3 text-sm">
              <span className="flex-1">
                <b>{j.layout_label}</b>
                {j.layout !== "alignment" && ` · ${j.cards} card${j.cards === 1 ? "" : "s"}`}
                <span className="block text-xs text-neutral-500">
                  {new Date(j.created_at).toLocaleString("en-GB", { timeZone: "Asia/Karachi", dateStyle: "medium", timeStyle: "short" })}
                </span>
              </span>
              {j.status === "done" ? (
                <Button
                  variant="secondary"
                  onClick={() => download(`/focal/print-jobs/${j.id}/file`, auth, j.file_name ?? "cards.pdf").catch((e) => setError(e.message))}
                >
                  Download
                </Button>
              ) : j.status === "failed" ? (
                <span className="text-red-700">{j.error}</span>
              ) : (
                <span className="text-neutral-600">Preparing…</span>
              )}
            </li>
          ))}
        </ul>
      </section>
    </main>
  );
}
