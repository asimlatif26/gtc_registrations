"use client";
// Hand-over (required, G5): tick students who received their printed card, or scan the card's QR, which also
// confirms it's the current version of this institute's card.
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useCallback, useEffect, useState } from "react";
import { api, ApiError, tokens } from "@/lib/client";
import type { CardStatus } from "@/lib/types";
import { Button, ErrorBox } from "@/components/ui";
import { QrScanner } from "@/components/qr-scanner";

const auth = { focal: true };
type Row = { id: string; full_name: string; attendee_code: string };
type Pending = { printed_not_handed_over: Row[]; not_printed: Row[] };

export default function HandoverPage() {
  const router = useRouter();
  const [p, setP] = useState<Pending | null>(null);
  const [status, setStatus] = useState<CardStatus | null>(null);
  const [sel, setSel] = useState<Set<string>>(new Set());
  const [scan, setScan] = useState(false);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [version, setVersion] = useState(0);
  const refresh = useCallback(() => setVersion((v) => v + 1), []);

  useEffect(() => {
    const fail = (e: unknown) => {
      if (e instanceof ApiError && (e.status === 401 || e.status === 403)) {
        tokens.setFocal(null);
        router.replace("/institute/login");
      } else setMsg({ ok: false, text: "Could not load." });
    };
    api<Pending>("/focal/handovers/pending", { auth })
      .then((x) => {
        setP(x);
        setSel(new Set());
      })
      .catch(fail);
    api<CardStatus>("/focal/cards/status", { auth }).then(setStatus).catch(fail);
  }, [router, version]);

  const onScan = useCallback(
    async (token: string) => {
      try {
        const r = await api<{ full_name: string; attendee_code: string }>("/focal/handovers", { auth, body: { token } });
        setMsg({ ok: true, text: `✓ ${r.full_name} (${r.attendee_code}) handed over.` });
        refresh();
      } catch (e) {
        setMsg({ ok: false, text: e instanceof ApiError ? e.message : "Could not record." });
      }
    },
    [refresh],
  );

  async function tick() {
    try {
      const r = await api<{ handed_over: string[]; skipped: unknown[] }>("/focal/handovers", { auth, body: { ids: [...sel] } });
      setMsg({ ok: true, text: `Recorded ${r.handed_over.length} hand-over(s).` });
      refresh();
    } catch (e) {
      setMsg({ ok: false, text: e instanceof ApiError ? e.message : "Could not record." });
    }
  }

  if (!p) return <main className="p-10">Loading…</main>;
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-6 px-6 py-10">
      <Link href="/institute" className="text-sm text-green-800 underline">
        ← Dashboard
      </Link>
      <h1 className="text-2xl font-semibold">Hand-over</h1>
      {status && (
        <p className="text-sm text-neutral-600">
          {status.handed_over} of {status.approved} cards handed over · {status.printed} printed. Students without a
          recorded hand-over are flagged at the gate.
        </p>
      )}
      {msg &&
        (msg.ok ? (
          <p className="rounded border border-green-200 bg-green-50 px-3 py-2 text-sm text-green-900" role="status">
            {msg.text}
          </p>
        ) : (
          <ErrorBox message={msg.text} />
        ))}

      <section className="flex flex-col gap-3 rounded-lg border p-4">
        <div className="flex items-center justify-between">
          <h2 className="font-semibold">Scan cards as you hand them out</h2>
          <Button variant={scan ? "secondary" : "primary"} onClick={() => setScan(!scan)}>
            {scan ? "Stop camera" : "Start camera"}
          </Button>
        </div>
        {scan && <QrScanner onScan={onScan} />}
      </section>

      <section className="flex flex-col gap-2">
        <div className="flex items-center justify-between">
          <h2 className="font-semibold">Printed, not handed over ({p.printed_not_handed_over.length})</h2>
          <Button disabled={sel.size === 0} onClick={tick}>
            Mark handed over ({sel.size})
          </Button>
        </div>
        <ul className="divide-y rounded-lg border">
          {p.printed_not_handed_over.length === 0 && <li className="p-4 text-sm text-neutral-500">Nobody waiting.</li>}
          {p.printed_not_handed_over.map((r) => (
            <li key={r.id}>
              <label className="flex items-center gap-3 p-3 text-sm">
                <input
                  type="checkbox"
                  checked={sel.has(r.id)}
                  onChange={(e) => {
                    const s = new Set(sel);
                    if (e.target.checked) s.add(r.id);
                    else s.delete(r.id);
                    setSel(s);
                  }}
                />
                <span className="flex-1 font-medium">{r.full_name}</span>
                <span className="font-mono text-xs">{r.attendee_code}</span>
              </label>
            </li>
          ))}
        </ul>
      </section>

      {p.not_printed.length > 0 && (
        <section className="flex flex-col gap-2">
          <h2 className="font-semibold">Not printed yet ({p.not_printed.length})</h2>
          <p className="text-sm text-neutral-600">
            Print these from <Link className="text-green-800 underline" href="/institute/print">Print cards</Link> first.
          </p>
          <ul className="divide-y rounded-lg border text-sm">
            {p.not_printed.map((r) => (
              <li key={r.id} className="flex p-3">
                <span className="flex-1">{r.full_name}</span>
                <span className="font-mono text-xs">{r.attendee_code}</span>
              </li>
            ))}
          </ul>
        </section>
      )}
    </main>
  );
}
