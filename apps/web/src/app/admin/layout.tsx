"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { Suspense } from "react";
import { tokens } from "@/lib/client";

const NAV = [
  { href: "/admin/institutes", label: "Institutes" },
  { href: "/admin/seats", label: "Seats" },
  { href: "/admin/registrations", label: "Registrations" },
  { href: "/admin/walk-ins", label: "Walk-ins" },
  { href: "/admin/slips", label: "Slips" },
  { href: "/admin/staff", label: "Staff" },
  { href: "/admin/exports", label: "Exports" },
];

function AdminNav() {
  const path = usePathname();
  const router = useRouter();
  if (path === "/admin/login" || path === "/admin") return null;
  return (
    <nav className="border-b border-neutral-200 bg-white">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center gap-1 px-4 py-2 text-sm">
        <Link href="/" className="mr-3 font-semibold text-green-900">
          GTC 2027 · Organizers
        </Link>
        {NAV.map((n) => (
          <Link
            key={n.href}
            href={n.href}
            className={`rounded px-2 py-1 ${path.startsWith(n.href) ? "bg-green-100 text-green-900" : "hover:bg-neutral-100"}`}
          >
            {n.label}
          </Link>
        ))}
        <button
          className="ml-auto rounded px-2 py-1 text-neutral-600 hover:bg-neutral-100"
          onClick={() => {
            tokens.setAdmin(null);
            router.replace("/admin/login");
          }}
        >
          Sign out
        </button>
      </div>
    </nav>
  );
}

export default function AdminLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <>
      <Suspense fallback={null}>
        <AdminNav />
      </Suspense>
      {children}
    </>
  );
}
