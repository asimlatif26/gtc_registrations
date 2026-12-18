"use client";
// Admin approves walk-ins entered at the help desk (DECISIONS S5). Seat rules apply.
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { api, ApiError, tokens } from "@/lib/client";
import { REG_STATUS_LABEL, type DeskRow } from "@/lib/types";
import { Button, ErrorBox } from "@/components/ui";

const auth = { admin: true };

export default function WalkInsPage() {
  const router = useRouter();
  const [rows, setRows] = useState<DeskRow[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState(0);
  useEffect(() => {
    if (!tokens.admin()) {
      router.replace("/admin/login");
      return;
    }
    api<DeskRow[]>("/admin/walk-ins", { auth })
      .then(setRows)
      .catch((e) => (e instanceof ApiError && e.status === 401 ? router.replace("/admin/login") : setError("Could not load.")));
  }, [router, version]);
  return (
    <main className="mx-auto flex w-full max-w-4xl flex-1 flex-col gap-6 px-6 py-10">
      <Link href="/admin/institutes" className="text-sm text-green-800 underline">
        ← Institutes
      </Link>
      <h1 className="text-2xl font-semibold">Walk-ins</h1>
      <ErrorBox message={error} />
      <ul className="divide-y rounded-lg border text-sm">
        {rows.length === 0 && <li className="p-4 text-neutral-500">No walk-ins yet.</li>}
        {rows.map((r) => (
          <li key={r.id} className="flex flex-wrap items-center gap-3 p-3">
            <span className="flex-1">
              <b>{r.full_name}</b> · {r.institute} · {r.enrollment_no}
              <span className="block text-xs text-neutral-500">
                {REG_STATUS_LABEL[r.status]} · {r.id_masked} · photo {r.has_photo ? "✓" : "missing"}
              </span>
            </span>
            {r.status === "submitted" && (
              <Button
                onClick={async () => {
                  setError(null);
                  try {
                    await api(`/admin/walk-ins/${r.id}/approve`, { auth, method: "POST" });
                    setVersion((v) => v + 1);
                  } catch (e) {
                    setError(e instanceof ApiError ? e.message : "Failed.");
                  }
                }}
              >
                Approve
              </Button>
            )}
          </li>
        ))}
      </ul>
    </main>
  );
}
