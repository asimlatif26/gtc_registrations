"use client";
// Focal person asks the organizers for more seats (one pending request at a time).
import { useEffect, useState } from "react";
import { api, ApiError } from "@/lib/client";
import type { SeatRequest } from "@/lib/types";
import { Button, ErrorBox, Field, inputCls } from "@/components/ui";

const auth = { focal: true };
const LABEL: Record<SeatRequest["status"], string> = {
  pending: "waiting for the organizers",
  approved: "granted",
  partially_approved: "partly granted",
  rejected: "not granted",
};

export function SeatRequestBox({ onChange }: { onChange: () => void }) {
  const [list, setList] = useState<SeatRequest[]>([]);
  const [open, setOpen] = useState(false);
  const [extra, setExtra] = useState("10");
  const [reason, setReason] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [version, setVersion] = useState(0);

  useEffect(() => {
    api<SeatRequest[]>("/focal/seat-requests", { auth }).then(setList).catch(() => {});
  }, [version]);

  const pending = list.find((r) => r.status === "pending");
  const last = list[0];
  return (
    <div className="flex flex-col gap-2 text-sm">
      {pending ? (
        <p className="text-amber-800">
          You asked for {pending.requested_extra} more seats: {LABEL.pending}.
        </p>
      ) : (
        <>
          {last && (
            <p className="text-neutral-600">
              Last request: {last.requested_extra} seats, {LABEL[last.status]}
              {last.granted ? ` (${last.granted})` : ""}.
            </p>
          )}
          {!open ? (
            <button className="w-fit text-green-800 underline" onClick={() => setOpen(true)}>
              Need more seats?
            </button>
          ) : (
            <form
              className="flex flex-col gap-2"
              onSubmit={async (e) => {
                e.preventDefault();
                setError(null);
                try {
                  await api("/focal/seat-requests", { auth, body: { extra: Number(extra), reason } });
                  setOpen(false);
                  setReason("");
                  setVersion((v) => v + 1);
                  onChange();
                } catch (err) {
                  setError(err instanceof ApiError ? err.message : "Could not send the request.");
                }
              }}
            >
              <ErrorBox message={error} />
              <div className="grid grid-cols-[6rem_1fr] gap-2">
                <Field label="Extra seats">
                  <input className={inputCls} type="number" min={1} max={500} required value={extra} onChange={(e) => setExtra(e.target.value)} />
                </Field>
                <Field label="Why?">
                  <input className={inputCls} required minLength={3} placeholder="e.g. 20 students on the waitlist" value={reason} onChange={(e) => setReason(e.target.value)} />
                </Field>
              </div>
              <div className="flex gap-2">
                <Button>Send request</Button>
                <Button type="button" variant="secondary" onClick={() => setOpen(false)}>
                  Cancel
                </Button>
              </div>
            </form>
          )}
        </>
      )}
    </div>
  );
}
