"use client";

import { useEffect, useState } from "react";
import { api } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import { Card, ErrorState, LoadingState, PageHeader } from "@/components/ui";
import type { AuditLog } from "@/lib/types";

export default function AuditPage() {
  const { user } = useAuth();
  const [items, setItems] = useState<AuditLog[]>([]);
  const [error, setError] = useState("");

  useEffect(() => {
    api.auth.auditLogs()
      .then((page) => setItems(page.items))
      .catch((caught) => setError(caught instanceof Error ? caught.message : "Unable to load audit logs."));
  }, []);

  if (user?.role !== "ADMIN") return <Card title="Administrator access required"><p className="text-sm text-slate-600">Only administrators can view security audit history.</p></Card>;
  return (
    <>
      <PageHeader title="Audit logs" description="Security-relevant authentication and administration events. Secrets and raw session tokens are never displayed." />
      {error && <ErrorState message={error} />}
      {!error && !items.length ? <LoadingState label="Loading audit history..." /> : null}
      {items.length > 0 && <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white"><table className="min-w-full text-left text-sm"><thead className="bg-slate-50 text-xs uppercase text-slate-500"><tr><th className="px-4 py-3">Actor</th><th className="px-4 py-3">Action</th><th className="px-4 py-3">Resource</th><th className="px-4 py-3">Outcome</th><th className="px-4 py-3">Correlation ID</th><th className="px-4 py-3">Time</th></tr></thead><tbody className="divide-y divide-slate-100">{items.map((item) => <tr key={item.id}><td className="px-4 py-3">{item.actor?.display_name ?? "Unauthenticated"}</td><td className="px-4 py-3 font-mono text-xs">{item.action}</td><td className="px-4 py-3">{item.resource_type ?? "—"} {item.resource_id ?? ""}</td><td className="px-4 py-3">{item.outcome}</td><td className="px-4 py-3 font-mono text-xs">{item.correlation_id ?? "—"}</td><td className="px-4 py-3 whitespace-nowrap">{new Date(item.timestamp).toLocaleString()}</td></tr>)}</tbody></table></div>}
    </>
  );
}
