"use client";
// Public "check a card" page (docs/PUBLIC_VERIFY.md): scan the card's QR or type the attendee code. Shows only
// validity, institute, category and days; never the holder's name, photo or ID.
import { useState } from "react";
import { API_URL } from "@/lib/api";
import { api, ApiError } from "@/lib/client";
import { Button, ErrorBox, Field, inputCls } from "@/components/ui";
import { QrScanner } from "@/components/qr-scanner";

type Result = {
  result: "valid" | "replaced" | "not_valid" | "invalid";
  event: string | null;
  institute: { name: string; short_name: string; colour_hex: string | null; logo_url: string | null } | null;
  category: string | null;
  days: string[] | null;
  credential?: "card" | "slip";
};

const VIEW: Record<Result["result"], { icon: string; title: string; tone: string }> = {
  valid: { icon: "✅", title: "Valid card", tone: "border-green-300 bg-green-50 text-green-950" },
  replaced: { icon: "⚠️", title: "This card has been replaced by a newer one", tone: "border-amber-300 bg-amber-50 text-amber-950" },
  not_valid: { icon: "❌", title: "This card is not valid", tone: "border-red-300 bg-red-50 text-red-950" },
  invalid: { icon: "❌", title: "Not a valid Greening the Capital card", tone: "border-red-300 bg-red-50 text-red-950" },
};

export default function VerifyPage() {
  const [code, setCode] = useState("");
  const [scan, setScan] = useState(false);
  const [res, setRes] = useState<Result | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function check(body: { token?: string; code?: string }) {
    setError(null);
    setBusy(true);
    try {
      setRes(await api<Result>("/public/verify", { body }));
      setScan(false);
    } catch (e) {
      setError(e instanceof ApiError ? e.message : "Could not check the card.");
    } finally {
      setBusy(false);
    }
  }

  const v = res ? VIEW[res.result] : null;
  return (
    <main className="mx-auto flex w-full max-w-xl flex-1 flex-col gap-6 px-6 py-12">
      <div>
        <h1 className="text-2xl font-semibold">Check a conference card</h1>
        <p className="text-sm text-neutral-600">
          Greening the Capital Conference, 19–21 January 2027. Scan the QR on the back of the card, or type the code
          printed under it.
        </p>
      </div>

      {res && v && (
        <section className={`flex flex-col gap-3 rounded-lg border p-4 ${v.tone}`} aria-live="polite">
          <p className="text-lg font-semibold">
            <span aria-hidden>{v.icon}</span> {v.title}
          </p>
          {res.result === "valid" && res.institute && (
            <>
              <div className="flex items-center gap-3 rounded px-3 py-2 text-white" style={{ background: res.institute.colour_hex ?? "#1F5F3A" }}>
                {res.institute.logo_url && (
                  // eslint-disable-next-line @next/next/no-img-element
                  <img src={`${API_URL}${res.institute.logo_url}`} alt="" className="h-10 w-10 rounded bg-white object-contain p-0.5" />
                )}
                <span className="font-semibold">{res.institute.name}</span>
              </div>
              <p className="text-sm">
                {res.event}
                <br />
                {res.category}
                {res.credential === "slip" ? " (paper entry slip)" : ""} · valid on {res.days?.join(", ")}
              </p>
              <p className="text-xs">If you found this card, please return it to the address on its back.</p>
            </>
          )}
          <Button
            variant="secondary"
            className="w-fit"
            onClick={() => {
              setRes(null);
              setCode("");
            }}
          >
            Check another card
          </Button>
        </section>
      )}

      {!res && (
        <>
          <section className="flex flex-col gap-3">
            <Button className="w-fit" variant={scan ? "secondary" : "primary"} onClick={() => setScan(!scan)}>
              {scan ? "Stop camera" : "Scan the QR with your camera"}
            </Button>
            {scan && <QrScanner paused={busy} onScan={(t) => check({ token: t })} />}
          </section>
          <form
            className="flex flex-col gap-3"
            onSubmit={(e) => {
              e.preventDefault();
              if (code.trim()) check({ code: code.trim() });
            }}
          >
            <Field label="Or type the card code" hint="Like GTC27-QAU-00041-X, printed under the QR.">
              <input className={`${inputCls} font-mono uppercase`} value={code} onChange={(e) => setCode(e.target.value)} />
            </Field>
            <Button className="w-fit" disabled={busy || !code.trim()}>
              Check
            </Button>
          </form>
        </>
      )}
      <ErrorBox message={error} />
    </main>
  );
}
