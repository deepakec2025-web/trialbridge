"use client";

import { Beaker, ShieldCheck } from "lucide-react";
import { useEffect, useMemo, useState } from "react";
import { apiBaseUrl } from "@/lib/api-client";
import { ErrorState } from "@/components/ui";

const messages: Record<string, string> = {
  account_pending: "Your verified account is awaiting administrator activation.",
  account_restricted: "This account is suspended or deactivated.",
  invalid_state: "The sign-in request expired or was invalid. Please try again.",
  invalid_nonce: "Google Sign-In could not be safely verified. Please try again.",
  invalid_identity_token: "Google Sign-In could not be safely verified.",
  unverified_email: "Google Sign-In requires a verified email address.",
  sign_in_failed: "Sign-in did not complete. Please try again.",
};

export default function LoginPage() {
  const [query, setQuery] = useState("");
  useEffect(() => queueMicrotask(() => setQuery(window.location.search)), []);
  const error = useMemo(() => {
    const code = new URLSearchParams(query).get("error") ?? "";
    return messages[code] ?? (code ? messages.sign_in_failed : "");
  }, [query]);
  const returnTo = useMemo(() => {
    const candidate = new URLSearchParams(query).get("returnTo") ?? "/";
    return candidate.startsWith("/") && !candidate.startsWith("//") ? candidate : "/";
  }, [query]);

  return (
    <main className="grid min-h-screen bg-slate-950 lg:grid-cols-2">
      <section className="flex flex-col justify-between p-8 text-white sm:p-12">
        <div className="flex items-center gap-3"><span className="flex size-11 items-center justify-center rounded-xl bg-teal-400 text-slate-950"><Beaker className="size-6" /></span><div><p className="text-xl font-semibold">TrialBridge</p><p className="text-sm text-slate-400">Secure research-support workspace</p></div></div>
        <div className="max-w-xl py-16"><p className="text-sm font-semibold uppercase tracking-[0.2em] text-teal-300">Clinical trial intelligence</p><h1 className="mt-5 text-4xl font-semibold leading-tight sm:text-5xl">Controlled access for a small research team.</h1><p className="mt-6 text-lg leading-8 text-slate-300">Discover public trials, review deterministic criteria, and explore synthetic recruitment workflows with role-based permissions and auditable actions.</p><ul className="mt-8 space-y-3 text-sm text-slate-300"><li className="flex gap-3"><ShieldCheck className="size-5 text-teal-400" />Google identity verification with secure server sessions</li><li className="flex gap-3"><ShieldCheck className="size-5 text-teal-400" />Administrator approval for new team members</li><li className="flex gap-3"><ShieldCheck className="size-5 text-teal-400" />Synthetic data only; no real patient recruitment</li></ul></div>
        <p className="text-xs leading-5 text-slate-500">Not clinically validated. Not for eligibility decisions, diagnosis, treatment, or real patient recruitment.</p>
      </section>
      <section className="flex items-center justify-center bg-white p-6 sm:p-12">
        <div className="w-full max-w-md">
          <h2 className="text-2xl font-semibold text-slate-950">Sign in to TrialBridge</h2>
          <p className="mt-2 text-sm leading-6 text-slate-500">Use your approved Google account. Passwords are never collected or stored by TrialBridge.</p>
          {error && <div className="mt-5"><ErrorState message={error} /></div>}
          <a href={`${apiBaseUrl}/api/auth/google/login?return_to=${encodeURIComponent(returnTo)}`} className="mt-7 flex w-full items-center justify-center gap-3 rounded-lg border border-slate-300 bg-white px-4 py-3 font-semibold text-slate-800 shadow-sm hover:bg-slate-50"><span className="text-lg font-bold text-blue-600">G</span>Continue with Google</a>
          <div className="mt-8 rounded-lg bg-amber-50 p-4 text-sm leading-6 text-amber-950"><strong>Synthetic-data notice:</strong> All patient profiles and recruitment records in TrialBridge are fictional research and software-test data.</div>
        </div>
      </section>
    </main>
  );
}
