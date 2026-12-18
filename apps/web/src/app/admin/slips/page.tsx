"use client";
// Paper entry slips (DECISIONS P1): generate a numbered stock with signed QRs, download to print 4 × A6 per A4 on
// coloured paper, void unused slips after the event. Binding to a person happens at the help desk.
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, ApiError, download, tokens } from "@/lib/client";
import type { SlipSummary } from "@/lib/types";
import { Button, ErrorBox, Field, inputCls } from "@/components/ui";

const auth = { admin: true };

export default function SlipsPage() {
  const router = useRouter();
  const [s, setS] = useState<SlipSummary | null>(null);
  const [count, setCount] = useState("100");
  const [range, setRange] = useState({ first: "", last: "" });
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    if (!tokens.admin()) {
      router.replace("/admin/login");
      return;
    }
    api<SlipSummary>("/admin/slips", { auth })
      .then(setS)
      .catch((e) => (e instanceof ApiError && e.status === 401 ? router.replace("/admin/login") : setError("Could not load.")));
  }, [router, version]);

  async function run(fn: () => Promise<void>) {
    setError(null);
    setNotice(null);
    setBusy(true);
    try {
      await fn();
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Failed.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-6 px-6 py-10">
      <Link href="/admin/institutes" className="text-sm text-green-800 underline">
        ← Institutes
      </Link>
      <h1 className="text-2xl font-semibold">Paper entry slips</h1>
      <p className="text-sm text-neutral-600">
        For walk-ins, lost and corrected cards on event days. Each slip has its own signed QR but no person until the
        help desk binds it, so a lost blank slip is useless. Print on coloured paper.
      </p>
      {s && (
        <p className="text-sm">
          Stock: <b>{s.blank}</b> blank · {s.bound} bound · {s.voided} voided
          {s.first && ` (serials ${s.first} to ${s.last})`}
        </p>
      )}
      <ErrorBox message={error} />
      {notice && <p className="rounded border border-green-200 bg-green-50 px-3 py-2 text-sm text-green-900">{notice}</p>}

      <section className="flex flex-col gap-3 rounded-lg border p-4">
        <h2 className="font-semibold">Make new slips</h2>
        <div className="flex items-end gap-2">
          <Field label="How many (up to 400)">
            <input className={`${inputCls} w-28`} type="number" min={1} max={400} value={count} onChange={(e) => setCount(e.target.value)} />
          </Field>
          <Button
            disabled={busy}
            onClick={() =>
              run(async () => {
                const r = await api<{ from: string; to: string; count: number }>("/admin/slips/generate", { auth, body: { count: Number(count) } });
                setRange({ first: r.from, last: r.to });
                setNotice(`Made ${r.count} slips, ${r.from} to ${r.to}. Download them below.`);
                setVersion((v) => v + 1);
              })
            }
          >
            Make slips
          </Button>
        </div>
      </section>

      <section className="flex flex-col gap-3 rounded-lg border p-4">
        <h2 className="font-semibold">Download for printing (4 per A4)</h2>
        <div className="flex flex-wrap items-end gap-2">
          <Field label="From serial">
            <input className={`${inputCls} w-28 font-mono`} placeholder="S-0001" value={range.first} onChange={(e) => setRange({ ...range, first: e.target.value })} />
          </Field>
          <Field label="To serial">
            <input className={`${inputCls} w-28 font-mono`} placeholder="S-0100" value={range.last} onChange={(e) => setRange({ ...range, last: e.target.value })} />
          </Field>
          <Button
            variant="secondary"
            disabled={busy || !range.first || !range.last}
            onClick={() =>
              run(() =>
                download(
                  `/admin/slips/pdf?first=${encodeURIComponent(range.first)}&last=${encodeURIComponent(range.last)}`,
                  auth,
                  "slips.pdf",
                ),
              )
            }
          >
            Download PDF
          </Button>
        </div>
      </section>

      <section className="flex flex-col gap-3 rounded-lg border border-red-200 p-4">
        <h2 className="font-semibold">After the event</h2>
        <Button
          className="w-fit"
          variant="danger"
          disabled={busy || !s?.blank}
          onClick={() =>
            window.confirm(`Void all ${s?.blank} blank slips? They will scan red at the gate.`) &&
            run(async () => {
              const r = await api<{ voided: number }>("/admin/slips/void", { auth, body: { all_blank: true, reason: "Unused after the event" } });
              setNotice(`Voided ${r.voided} blank slips.`);
              setVersion((v) => v + 1);
            })
          }
        >
          Void all blank slips
        </Button>
      </section>
    </main>
  );
}
