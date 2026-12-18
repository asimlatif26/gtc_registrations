"use client";
// Security Excel (SECURITY_PRIVACY.md §4): super admin only. The file holds full ID numbers, is password-protected,
// and can be downloaded once. The password is shown here once and never stored: send it separately from the file.
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, ApiError, download, tokens } from "@/lib/client";
import { Button, ErrorBox } from "@/components/ui";

const auth = { admin: true };
type Made = { id: string; password: string; rows: number; file_name: string };

export default function ExportsPage() {
  const router = useRouter();
  const [made, setMade] = useState<Made | null>(null);
  const [downloaded, setDownloaded] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    if (!tokens.admin()) router.replace("/admin/login");
  }, [router]);

  return (
    <main className="mx-auto flex w-full max-w-2xl flex-1 flex-col gap-6 px-6 py-10">
      <Link href="/admin/institutes" className="text-sm text-green-800 underline">
        ← Institutes
      </Link>
      <h1 className="text-2xl font-semibold">Security export</h1>
      <p className="text-sm text-neutral-600">
        Excel list of every approved attendee for event security, with full CNIC/B-Form/passport numbers and no photos.
        Super admins only; every export is logged. Due 11 January, plus updates for walk-ins.
      </p>
      <ErrorBox message={error} />
      {!made ? (
        <Button
          className="w-fit"
          disabled={busy}
          onClick={async () => {
            setError(null);
            setBusy(true);
            try {
              setMade(await api<Made>("/admin/exports/security", { auth, method: "POST" }));
            } catch (e) {
              setError(e instanceof ApiError ? e.message : "Export failed.");
            } finally {
              setBusy(false);
            }
          }}
        >
          Make security export
        </Button>
      ) : (
        <section className="flex flex-col gap-3 rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm">
          <p>
            {made.rows} attendees. File password (shown only now, not stored anywhere):
          </p>
          <p className="select-all rounded bg-white px-3 py-2 font-mono text-lg tracking-wider">{made.password}</p>
          <p>Send the password to security separately from the file (for example by phone or a different message).</p>
          <Button
            className="w-fit"
            disabled={downloaded}
            onClick={async () => {
              try {
                await download(`/admin/exports/security/${made.id}`, auth, made.file_name);
                setDownloaded(true);
              } catch (e) {
                setError(e instanceof ApiError ? e.message : "Download failed.");
              }
            }}
          >
            {downloaded ? "Downloaded (one time only)" : "Download file (one time)"}
          </Button>
        </section>
      )}
    </main>
  );
}
