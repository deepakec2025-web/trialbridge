"use client";

import {
  Activity,
  BarChart3,
  Beaker,
  ClipboardCheck,
  FileText,
  FlaskConical,
  Gauge,
  Menu,
  Search,
  Settings,
  ShieldCheck,
  Stethoscope,
  Users,
  X,
} from "lucide-react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState, type ReactNode } from "react";
import { api } from "@/lib/api-client";
import { useStudy } from "@/components/study-provider";

const navigation = [
  { href: "/", label: "Overview", icon: Gauge },
  { href: "/trial-discovery", label: "Trial Discovery", icon: Search },
  { href: "/eligibility", label: "Eligibility Criteria", icon: ClipboardCheck },
  { href: "/synthetic-lab", label: "Synthetic Patient Lab", icon: FlaskConical },
  { href: "/matching", label: "Patient Matching", icon: Users },
  { href: "/pre-screening", label: "Pre-Screening", icon: Stethoscope },
  { href: "/recruitment", label: "Recruitment Operations", icon: Activity },
  { href: "/study-intelligence", label: "Study Intelligence", icon: BarChart3 },
  { href: "/reports", label: "Reports", icon: FileText },
  { href: "/settings", label: "Settings", icon: Settings },
];

export function AppShell({ children }: { children: ReactNode }) {
  const pathname = usePathname();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [connected, setConnected] = useState<boolean | null>(null);
  const { selectedNctId } = useStudy();

  useEffect(() => {
    let active = true;
    const check = () =>
      api
        .health()
        .then(() => active && setConnected(true))
        .catch(() => active && setConnected(false));
    check();
    const timer = window.setInterval(check, 60000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, []);

  const page = navigation.find(
    (item) =>
      item.href === pathname ||
      (item.href !== "/" && pathname.startsWith(`${item.href}/`)),
  );

  return (
    <div className="min-h-screen">
      {mobileOpen && (
        <button
          className="fixed inset-0 z-30 bg-slate-950/40 lg:hidden"
          aria-label="Close navigation"
          onClick={() => setMobileOpen(false)}
        />
      )}
      <aside
        className={`fixed inset-y-0 left-0 z-40 flex w-72 flex-col border-r border-slate-800 bg-slate-950 text-slate-100 transition-transform lg:translate-x-0 ${
          mobileOpen ? "translate-x-0" : "-translate-x-full"
        }`}
      >
        <div className="flex h-18 items-center justify-between border-b border-slate-800 px-5">
          <Link href="/" className="flex items-center gap-3" onClick={() => setMobileOpen(false)}>
            <span className="flex size-9 items-center justify-center rounded-lg bg-teal-500 text-slate-950">
              <Beaker className="size-5" />
            </span>
            <div>
              <p className="text-lg font-semibold tracking-tight">TrialBridge</p>
              <p className="text-xs text-slate-400">Research support</p>
            </div>
          </Link>
          <button className="lg:hidden" onClick={() => setMobileOpen(false)} aria-label="Close navigation">
            <X className="size-5" />
          </button>
        </div>
        <nav className="flex-1 space-y-1 overflow-y-auto px-3 py-5" aria-label="Main navigation">
          {navigation.map((item) => {
            const active =
              item.href === pathname ||
              (item.href !== "/" && pathname.startsWith(`${item.href}/`));
            const Icon = item.icon;
            return (
              <Link
                key={item.href}
                href={item.href}
                onClick={() => setMobileOpen(false)}
                className={`flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition ${
                  active
                    ? "bg-teal-500 text-slate-950"
                    : "text-slate-300 hover:bg-slate-900 hover:text-white"
                }`}
                aria-current={active ? "page" : undefined}
              >
                <Icon className="size-4.5" />
                {item.label}
              </Link>
            );
          })}
        </nav>
        <div className="border-t border-slate-800 p-4">
          <div className="flex items-start gap-3 rounded-lg bg-slate-900 p-3">
            <ShieldCheck className="mt-0.5 size-4 text-teal-400" />
            <p className="text-xs leading-5 text-slate-400">
              Demo mode · Synthetic data only · No patient contact
            </p>
          </div>
        </div>
      </aside>

      <div className="lg:pl-72">
        <header className="sticky top-0 z-20 flex h-18 items-center border-b border-slate-200 bg-white/95 px-4 backdrop-blur sm:px-6">
          <button
            className="mr-3 rounded-lg p-2 text-slate-600 lg:hidden"
            onClick={() => setMobileOpen(true)}
            aria-label="Open navigation"
          >
            <Menu className="size-5" />
          </button>
          <div className="min-w-0">
            <p className="truncate font-semibold text-slate-900">
              {page?.label ?? "TrialBridge"}
            </p>
            <p className="truncate text-xs text-slate-500">
              {selectedNctId || "Select a study from Trial Discovery"}
            </p>
          </div>
          <div className="ml-auto flex items-center gap-3">
            <span className="hidden items-center gap-2 rounded-full border border-slate-200 px-3 py-1.5 text-xs font-medium text-slate-600 sm:inline-flex">
              <span
                className={`size-2 rounded-full ${
                  connected === true
                    ? "bg-emerald-500"
                    : connected === false
                      ? "bg-rose-500"
                      : "bg-amber-400"
                }`}
              />
              {connected === true
                ? "Backend connected"
                : connected === false
                  ? "Backend unavailable"
                  : "Checking backend"}
            </span>
            <span className="rounded-full bg-amber-50 px-3 py-1.5 text-xs font-semibold text-amber-800">
              Demo mode
            </span>
            <div className="flex size-9 items-center justify-center rounded-full bg-slate-900 text-xs font-bold text-white">
              DR
            </div>
          </div>
        </header>
        <main className="mx-auto max-w-[1600px] px-4 py-6 sm:px-6 lg:px-8">
          {children}
          <footer className="mt-8 border-t border-slate-200 pt-5 text-xs leading-5 text-slate-500">
            TrialBridge is a research-support prototype using public clinical
            trial information and synthetic patient data. It is not a clinically
            validated system and must not be used for real-world patient
            eligibility decisions, recruitment, diagnosis, or treatment.
          </footer>
        </main>
      </div>
    </div>
  );
}
