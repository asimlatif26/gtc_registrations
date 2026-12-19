import Link from "next/link";
import { Horizon, PARTNERS, PartnerLogo } from "@/components/brand";

const groups = [
  {
    title: "Institutes",
    links: [
      {
        href: "/institute/apply",
        label: "Register your institute",
        note: "Opens 24 December. One focal person per institute.",
      },
      {
        href: "/institute/login",
        label: "Focal person sign in",
        note: "Approve students, print their cards.",
      },
    ],
  },
  {
    title: "Students",
    links: [
      {
        href: "/join",
        label: "Register with your join code",
        note: "Opens 27 December. Ask your focal person for the code.",
      },
      {
        href: "/me",
        label: "Check my registration",
        note: "See your status or change your details.",
      },
    ],
  },
  {
    title: "Cards",
    links: [
      {
        href: "/verify",
        label: "Check a card",
        note: "Scan the QR code or type the card code.",
      },
    ],
  },
];

const steps = [
  "Your institute registers and gets seats from the organizers.",
  "Students register with the institute's join code.",
  "The focal person approves students and prints their cards.",
  "Bring your printed card. It is checked at the gate.",
];

const staff = [
  { href: "/admin/login", label: "Organizers" },
  { href: "/desk", label: "Help desk" },
  { href: "/gate", label: "Gate" },
];

export default function Home() {
  return (
    <main className="flex flex-1 flex-col">
      <section className="relative overflow-hidden bg-paper">
        <div className="mx-auto flex max-w-5xl flex-col items-center px-6 pt-8 text-center">
          <ul
            className="flex w-full items-center justify-between gap-4 sm:justify-center sm:gap-16"
            aria-label="Partners"
          >
            {PARTNERS.map((p) => (
              <li key={p.key}>
                <PartnerLogo
                  k={p.key}
                  name={p.name}
                  className="h-16 w-16 object-contain sm:h-20 sm:w-20"
                />
              </li>
            ))}
          </ul>
          <h1 className="mt-10 font-display leading-[0.92] font-black tracking-tight [font-stretch:125%]">
            <span className="block text-[clamp(2.6rem,9vw,5.75rem)] text-gold">
              Greening
            </span>
            <span className="block text-[clamp(2.6rem,9vw,5.75rem)] text-forest">
              the Capital
            </span>
            <span className="mt-2 block text-[clamp(1.4rem,4.2vw,2.6rem)] text-canopy">
              Conference
            </span>
          </h1>
          <p className="mt-5 text-lg font-medium sm:text-xl">
            Botanical Sciences and Allied Disciplines
          </p>
          <p className="mt-3 max-w-xl text-base text-ink/75">
            Promoting urban forestry, biodiversity, eco-restoration and a
            sustainable green capital.
          </p>
          <p className="mt-6 text-lg">
            <strong className="font-display font-extrabold text-canopy [font-stretch:112%]">
              19–21 January 2027
            </strong>
            <span className="block text-base text-ink/75">
              Gandhara Citizen Club, F-9 Park, Islamabad
            </span>
          </p>
        </div>
        <Horizon className="horizon-rise mt-6 block h-28 w-full sm:h-44" />
      </section>

      <section className="bg-forest text-paper">
        <div className="mx-auto grid max-w-5xl gap-10 px-6 pt-4 pb-14 md:grid-cols-[1fr_1fr_0.8fr]">
          {groups.map((g) => (
            <div key={g.title}>
              <h2 className="font-display text-sm font-bold text-gold-light [font-stretch:112%]">
                {g.title}
              </h2>
              <ul className="mt-3 flex flex-col gap-3">
                {g.links.map((l) => (
                  <li key={l.href}>
                    <Link
                      href={l.href}
                      className="group block rounded-md bg-paper px-4 py-3 text-ink ring-gold/0 transition-shadow hover:ring-2 hover:ring-gold"
                    >
                      <span className="block font-semibold text-canopy group-hover:underline">
                        {l.label}
                      </span>
                      <span className="block text-sm text-ink/70">
                        {l.note}
                      </span>
                    </Link>
                  </li>
                ))}
              </ul>
            </div>
          ))}
        </div>
      </section>

      <section className="bg-canopy text-paper">
        <div className="mx-auto max-w-5xl px-6 py-12">
          <h2 className="font-display text-xl font-extrabold [font-stretch:112%]">
            How registration works
          </h2>
          <ol className="mt-6 grid gap-6 sm:grid-cols-4">
            {steps.map((s, i) => (
              <li key={i} className="border-t-2 border-gold-light/70 pt-3">
                <span className="font-display text-2xl font-black text-gold-light">
                  {i + 1}
                </span>
                <p className="mt-1 text-sm leading-relaxed text-paper/90">
                  {s}
                </p>
              </li>
            ))}
          </ol>
        </div>
      </section>

      <footer className="mt-auto bg-paper">
        <div className="mx-auto flex max-w-5xl flex-col gap-4 px-6 py-8 text-sm sm:flex-row sm:items-end sm:justify-between">
          <p className="max-w-md text-ink/75">
            Organized by Prof. Dr. Mushtaq Ahmad, Department of Plant Sciences,
            Quaid-i-Azam University, Islamabad, with the Higher Education
            Commission and the Capital Development Authority.
          </p>
          <nav aria-label="Staff sign in" className="flex items-center gap-4">
            <span className="text-ink/60">Staff:</span>
            {staff.map((s) => (
              <Link
                key={s.href}
                href={s.href}
                className="text-forest underline underline-offset-2 hover:text-canopy"
              >
                {s.label}
              </Link>
            ))}
          </nav>
        </div>
      </footer>
    </main>
  );
}
