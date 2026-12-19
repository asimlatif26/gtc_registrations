import Link from "next/link";

const sections = [
  { href: "/institute/apply", label: "Register your institute", note: "Opens 24 December" },
  { href: "/join", label: "Student registration", note: "Use your institute's link or join code, opens 27 December" },
  { href: "/me", label: "My registration", note: "Students: check your status" },
  { href: "/institute/login", label: "Focal person sign in", note: "Approve your students" },
  { href: "/verify", label: "Check a card", note: "Scan or paste a card code" },
];

const staff = [
  { href: "/admin/login", label: "Organizers", note: "Admins and super admins" },
  { href: "/desk", label: "Help desk", note: "Event-day lookup, walk-ins, slips" },
  { href: "/gate", label: "Gate", note: "Scan cards (browser backup to the app)" },
];

export default function Home() {
  return (
    <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-10 px-6 py-16">
      <header className="flex flex-col gap-2">
        <p className="text-sm font-medium uppercase tracking-wide text-brand">19–21 January 2027 · Islamabad</p>
        <h1 className="text-3xl font-semibold">Greening the Capital Conference</h1>
        <p className="text-lg">Botanical Sciences and Allied Disciplines · Gandhara Citizen Club, F-9 Park</p>
      </header>
      <ul className="grid gap-4 sm:grid-cols-3">
        {sections.map((s) => (
          <li key={s.href}>
            <Link href={s.href} className="block rounded-lg border border-brand/30 p-4 hover:bg-brand/5">
              <span className="block font-medium">{s.label}</span>
              <span className="block text-sm opacity-70">{s.note}</span>
            </Link>
          </li>
        ))}
      </ul>
      <section className="flex flex-col gap-3">
        <h2 className="text-sm font-medium uppercase tracking-wide opacity-70">Staff sign in</h2>
        <ul className="grid gap-3 sm:grid-cols-3">
          {staff.map((s) => (
            <li key={s.href}>
              <Link href={s.href} className="block rounded-lg border border-neutral-300 p-3 text-sm hover:bg-neutral-50">
                <span className="block font-medium">{s.label}</span>
                <span className="block opacity-70">{s.note}</span>
              </Link>
            </li>
          ))}
        </ul>
      </section>
      <p className="text-xs opacity-60">Development build · local only</p>
    </main>
  );
}
