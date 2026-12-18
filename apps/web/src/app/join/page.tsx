"use client";
// Students without the full link can type their institute's join code (e.g. QAU-7K3P).
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { Button, Field, inputCls } from "@/components/ui";

export default function JoinCodeEntry() {
  const router = useRouter();
  const [code, setCode] = useState("");
  return (
    <main className="mx-auto flex w-full max-w-sm flex-1 flex-col gap-4 px-6 py-16">
      <h1 className="text-2xl font-semibold">Student registration</h1>
      <p className="text-sm text-neutral-600">
        Use the registration link your focal person shared, or type your institute&apos;s join code.
      </p>
      <form
        className="flex flex-col gap-4"
        onSubmit={(e) => {
          e.preventDefault();
          const c = code.trim().toUpperCase().replace(/\s+/g, "");
          if (c) router.push(`/join/${encodeURIComponent(c)}`);
        }}
      >
        <Field label="Join code" hint="Looks like QAU-7K3P.">
          <input
            className={`${inputCls} font-mono uppercase tracking-wider`}
            required
            value={code}
            onChange={(e) => setCode(e.target.value)}
          />
        </Field>
        <Button>Continue</Button>
      </form>
      <p className="text-sm">
        Already registered? <Link className="text-green-800 underline" href="/me">Check your registration</Link>.
      </p>
    </main>
  );
}
