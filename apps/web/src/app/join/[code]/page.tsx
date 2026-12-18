"use client";
// /join/{code}: institute landing -> email code -> registration form -> /me for photo, ID card and submit.
import { useParams, useRouter } from "next/navigation";
import { Suspense, useEffect, useState } from "react";
import { API_URL } from "@/lib/api";
import { api, ApiError } from "@/lib/client";
import type { JoinInfo, MyRegistration } from "@/lib/types";
import { DATA_NOTICE, ErrorBox } from "@/components/ui";
import { EmailCodeSignIn, emptyStudentForm, InstituteBand, StudentForm, toPayload } from "@/components/student";

export default function JoinPage() {
  return (
    <Suspense fallback={<main className="p-10">Loading…</main>}>
      <Join />
    </Suspense>
  );
}

function Join() {
  const { code } = useParams<{ code: string }>();
  const router = useRouter();
  const [info, setInfo] = useState<JoinInfo | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [step, setStep] = useState<"email" | "form">("email");

  useEffect(() => {
    api<JoinInfo>(`/join/${encodeURIComponent(code)}`)
      .then(setInfo)
      .catch((e) => setError(e instanceof ApiError ? e.message : "Could not load this link."));
  }, [code]);

  async function afterSignIn() {
    try {
      await api<MyRegistration>("/me/registrations/current", { auth: { registrant: true } });
      router.push("/me"); // already registered
    } catch {
      setStep("form");
    }
  }

  if (error)
    return (
      <main className="mx-auto w-full max-w-xl flex-1 px-6 py-16">
        <ErrorBox message={error} />
      </main>
    );
  if (!info) return <main className="p-10">Loading…</main>;

  const domains = info.email_domains.map((d) => `@${d}`).join(", ");
  return (
    <main className="mx-auto flex w-full max-w-xl flex-1 flex-col gap-6 px-6 py-10">
      <InstituteBand name={info.institute} shortName={info.short_name} colour={info.colour_hex} logo={`${API_URL}${info.logo_url}`} />
      <div>
        <h1 className="text-2xl font-semibold">Student registration</h1>
        <p className="text-sm text-neutral-600">
          Greening the Capital Conference, 19–21 January 2027, Islamabad. Your focal person reviews your registration;
          approved students collect a printed card from them.
        </p>
      </div>
      {step === "email" ? (
        <EmailCodeSignIn
          joinCode={code}
          hint={
            info.require_institutional_email
              ? `Use your institute email (${domains}).`
              : domains
                ? `Any email works. Using your institute email (${domains}) helps your focal person recognise you.`
                : "Any email works."
          }
          onSignedIn={afterSignIn}
        />
      ) : (
        <>
          <h2 className="text-lg font-semibold">Your details</h2>
          <StudentForm
            initial={emptyStudentForm}
            editing={false}
            submitLabel="Save and continue"
            onSubmit={async (f) => {
              await api("/me/registrations", { auth: { registrant: true }, body: { join_code: code, ...toPayload(f) } });
              router.push("/me");
            }}
          />
        </>
      )}
      <p className="text-xs text-neutral-500">{DATA_NOTICE}</p>
    </main>
  );
}
