"use client";

import { Database, ExternalLink, ShieldCheck } from "lucide-react";
import { useState } from "react";
import { api, apiBaseUrl } from "@/lib/api-client";
import {
  buttonClass,
  Card,
  ErrorState,
  MetricCard,
  PageHeader,
  SuccessMessage,
} from "@/components/ui";

export default function SettingsPage() {
  const [status, setStatus] = useState<"idle" | "connected" | "error">("idle");
  const [error, setError] = useState("");

  async function testConnection() {
    setStatus("idle");
    setError("");
    try {
      await api.health();
      setStatus("connected");
    } catch (caught) {
      setStatus("error");
      setError(caught instanceof Error ? caught.message : "Connection failed.");
    }
  }

  return (
    <>
      <PageHeader title="Settings" description="Connection configuration and prototype safety information. TrialBridge does not contain an authentication module." />
      <div className="grid gap-4 sm:grid-cols-3">
        <MetricCard label="Application version" value={process.env.NEXT_PUBLIC_APP_VERSION ?? "0.1.0"} />
        <MetricCard label="Mode" value="Demo" detail="No authentication or credentials" />
        <MetricCard label="Data policy" value="Synthetic only" detail="No contact or EHR integration" />
      </div>
      <div className="mt-6 grid gap-6 xl:grid-cols-2">
        <Card title="Backend API connection" description="Configured through frontend environment variables and a same-origin Next.js proxy.">
          <dl className="space-y-4 text-sm"><div><dt className="text-slate-500">Browser API base URL</dt><dd className="mt-1 break-all rounded bg-slate-50 p-3 font-mono">{apiBaseUrl}</dd></div><div><dt className="text-slate-500">Server proxy target</dt><dd className="mt-1 rounded bg-slate-50 p-3">Configured with BACKEND_API_URL; defaults to http://localhost:8000</dd></div></dl>
          <button className={`${buttonClass} mt-5`} onClick={() => void testConnection()}><Database className="size-4" /> Test connection</button>
          {status === "connected" && <div className="mt-4"><SuccessMessage>Backend health endpoint responded successfully.</SuccessMessage></div>}
          {status === "error" && <div className="mt-4"><ErrorState message={error} /></div>}
        </Card>
        <Card title="Demo identity" description="Existing demo actor convention only; this is not authentication.">
          <div className="flex items-center gap-4"><div className="flex size-14 items-center justify-center rounded-full bg-slate-900 font-semibold text-white">DR</div><div><p className="font-semibold">Demo Researcher</p><p className="text-sm text-slate-500">Actor: SYSTEM_DEMO_REVIEWER</p></div></div>
          <p className="mt-5 text-sm leading-6 text-slate-600">No password, login, access token, role enforcement, or user security is claimed by this frontend.</p>
        </Card>
        <Card title="Synthetic data safety" description="Mandatory prototype safeguards.">
          <ul className="space-y-3 text-sm text-slate-700"><li className="flex gap-2"><ShieldCheck className="size-4 shrink-0 text-teal-700" /> Synthetic profiles only; no real patient input fields.</li><li className="flex gap-2"><ShieldCheck className="size-4 shrink-0 text-teal-700" /> No EHR upload, email, SMS, WhatsApp, or patient contact controls.</li><li className="flex gap-2"><ShieldCheck className="size-4 shrink-0 text-teal-700" /> Matching is calculated only by the backend and never represented as final eligibility.</li><li className="flex gap-2"><ShieldCheck className="size-4 shrink-0 text-teal-700" /> Study intelligence is deterministic and requires human interpretation.</li></ul>
        </Card>
        <Card title="Project information" description="TrialBridge Modules 1–8">
          <p className="text-sm leading-6 text-slate-600">FastAPI backend with SQLite/PostgreSQL-compatible persistence, deterministic synthetic workflows, and a Next.js research-support dashboard.</p>
          <a href="https://github.com/deepakec2025-web/trialbridge" target="_blank" rel="noreferrer" className={`${buttonClass} mt-5`}><ExternalLink className="size-4" /> View repository</a>
        </Card>
      </div>
      <div className="mt-6 rounded-xl border border-amber-300 bg-amber-50 p-5 text-sm leading-6 text-amber-900"><strong>Prototype limitation:</strong> TrialBridge is a research-support prototype using public clinical trial information and synthetic patient data. It is not a clinically validated system and must not be used for real-world patient eligibility decisions, recruitment, diagnosis, or treatment.</div>
    </>
  );
}
