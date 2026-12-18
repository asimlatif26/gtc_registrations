import { Suspense } from "react";
import { fetchPublicKeys } from "@/lib/api";

// Placeholder for PUBLIC_VERIFY.md. Phase 4 adds token entry and verification (steps 1–7 of QR_SPEC §4).
// For now it proves the portal can reach the API and lists the trusted signing keys.
async function KeyList() {
  const keys = await fetchPublicKeys().catch(() => null);
  if (keys === null) {
    return <p className="text-sm text-red-700">API not reachable. Is it running on port 8000?</p>;
  }
  return (
    <ul className="font-mono text-sm">
      {keys.map((k) => (
        <li key={k.kid}>
          {k.kid} · {k.alg} · fingerprint {k.fingerprint}
        </li>
      ))}
    </ul>
  );
}

export default function VerifyPage() {
  return (
    <main className="mx-auto flex w-full max-w-2xl flex-1 flex-col gap-6 px-6 py-16">
      <h1 className="text-2xl font-semibold">Check a conference card</h1>
      <p>Card checking opens before the event. Signing keys trusted by this site:</p>
      <Suspense fallback={<p className="text-sm">Loading…</p>}>
        <KeyList />
      </Suspense>
    </main>
  );
}
