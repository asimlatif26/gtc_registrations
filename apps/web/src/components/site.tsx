"use client";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { PARTNERS, PartnerLogo } from "@/components/brand";

// Staff tools keep a plain working screen; the home page has its own full header.
const NO_HEADER = ["/admin", "/desk", "/gate"];

export function SiteHeader() {
  const path = usePathname();
  if (path === "/" || NO_HEADER.some((p) => path.startsWith(p))) return null;
  return (
    <header className="border-b border-forest/15 bg-paper/90">
      <div className="mx-auto flex max-w-5xl items-center gap-4 px-6 py-3">
        <Link
          href="/"
          className="font-display text-lg leading-tight font-extrabold text-forest [font-stretch:125%]"
        >
          Greening the Capital
          <span className="block font-sans text-xs font-normal tracking-normal text-ink/70 [font-stretch:100%]">
            19–21 January 2027, Islamabad
          </span>
        </Link>
        <div className="ml-auto flex items-center gap-3">
          {PARTNERS.map((p) => (
            <PartnerLogo
              key={p.key}
              k={p.key}
              name={p.name}
              className="h-9 w-9 object-contain sm:h-10 sm:w-10"
            />
          ))}
        </div>
      </div>
    </header>
  );
}

