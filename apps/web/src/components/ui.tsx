"use client";
import type { ReactNode } from "react";

export function Field({
  label,
  error,
  hint,
  children,
}: {
  label: string;
  error?: string;
  hint?: string;
  children: ReactNode;
}) {
  // Hint and error sit outside the <label> so the field's accessible name is just the label text.
  return (
    <div className="flex flex-col gap-1 text-sm">
      <label className="flex flex-col gap-1">
        <span className="font-medium">{label}</span>
        {children}
      </label>
      {hint && !error && <span className="text-xs text-neutral-500">{hint}</span>}
      {error && <span className="text-xs text-red-700">{error}</span>}
    </div>
  );
}

export const inputCls =
  "rounded border border-neutral-300 px-3 py-2 text-sm focus:border-green-700 focus:outline-none disabled:bg-neutral-100";

export function Button({
  variant = "primary",
  ...rest
}: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "danger" }) {
  const styles = {
    primary: "bg-green-800 text-white hover:bg-green-900",
    secondary: "border border-neutral-300 bg-white hover:bg-neutral-50",
    danger: "bg-red-700 text-white hover:bg-red-800",
  }[variant];
  return (
    <button
      {...rest}
      className={`rounded px-4 py-2 text-sm font-medium disabled:opacity-50 ${styles} ${rest.className ?? ""}`}
    />
  );
}

export function ErrorBox({ message }: { message: string | null }) {
  if (!message) return null;
  return <p className="rounded border border-red-200 bg-red-50 px-3 py-2 text-sm text-red-800">{message}</p>;
}

export function SwatchChip({ hex, label, selected, onClick }: { hex: string; label?: string; selected?: boolean; onClick?: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={`flex items-center gap-2 rounded border px-2 py-1 text-xs ${selected ? "border-black ring-2 ring-black" : "border-neutral-300"}`}
    >
      <span className="inline-block h-6 w-6 rounded" style={{ background: hex }} />
      <span className="font-mono">{label ?? hex}</span>
    </button>
  );
}

/** A small mock of the card header so people can see white text on the colour. Not the real card design. */
export function CardStrip({ hex, shortName, logoUrl }: { hex: string; shortName: string; logoUrl?: string | null }) {
  return (
    <div className="flex h-16 w-64 items-center gap-3 rounded px-3 text-white" style={{ background: hex }}>
      {logoUrl && (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={logoUrl} alt="" className="h-11 w-11 rounded bg-white object-contain p-0.5" />
      )}
      <span className="text-xl font-bold tracking-wide">{shortName || "SHORT"}</span>
    </div>
  );
}

// One-line notice required on every form (docs/SECURITY_PRIVACY.md §3).
export const DATA_NOTICE =
  "Your details are shared with your institute's focal person and event security, and kept by the organizers for future conferences.";
