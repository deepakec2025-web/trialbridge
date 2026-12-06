"use client";

import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api-client";
import { useAuth } from "@/lib/auth-context";
import { Card, ErrorState, LoadingState, PageHeader } from "@/components/ui";
import type { AuthUser, UserRole, AccountStatus } from "@/lib/types";

export default function UserManagementPage() {
  const { user } = useAuth();
  const [users, setUsers] = useState<AuthUser[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  const load = useCallback(async () => {
    setLoading(true);
    try {
      setUsers(await api.auth.users());
      setError("");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Unable to load users.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => queueMicrotask(() => void load()), [load]);

  async function updateUser(item: AuthUser, kind: "role" | "status", value: string) {
    const prompt = `Confirm ${kind} change for ${item.email} to ${value}?`;
    if (!window.confirm(prompt)) return;
    try {
      const updated =
        kind === "role"
          ? await api.auth.updateRole(item.id, value as UserRole)
          : await api.auth.updateStatus(item.id, value as AccountStatus);
      setUsers((items) => items.map((entry) => entry.id === item.id ? updated : entry));
      setError("");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "The update failed.");
    }
  }

  if (user?.role !== "ADMIN") return <Card title="Administrator access required"><p className="text-sm text-slate-600">Only administrators can manage TrialBridge users.</p></Card>;
  return (
    <>
      <PageHeader title="User management" description="Activate approved team members, suspend access, and assign least-privilege roles." />
      {error && <ErrorState message={error} />}
      {loading ? <LoadingState label="Loading users..." /> : (
        <div className="overflow-hidden rounded-xl border border-slate-200 bg-white">
          <div className="overflow-x-auto"><table className="min-w-full text-left text-sm"><thead className="bg-slate-50 text-xs uppercase text-slate-500"><tr><th className="px-4 py-3">User</th><th className="px-4 py-3">Role</th><th className="px-4 py-3">Status</th><th className="px-4 py-3">Last login</th></tr></thead><tbody className="divide-y divide-slate-100">{users.map((item) => <tr key={item.id}><td className="px-4 py-4"><p className="font-medium text-slate-900">{item.display_name}</p><p className="text-xs text-slate-500">{item.email}</p></td><td className="px-4 py-4"><select aria-label={`Role for ${item.email}`} value={item.role} disabled={item.id === user.id} onChange={(event) => void updateUser(item, "role", event.target.value)} className="rounded border border-slate-300 px-2 py-1.5">{(["ADMIN", "RESEARCHER", "REVIEWER", "VIEWER"] as UserRole[]).map((role) => <option key={role}>{role}</option>)}</select></td><td className="px-4 py-4"><select aria-label={`Status for ${item.email}`} value={item.account_status} disabled={item.id === user.id} onChange={(event) => void updateUser(item, "status", event.target.value)} className="rounded border border-slate-300 px-2 py-1.5">{(["PENDING", "ACTIVE", "SUSPENDED", "DEACTIVATED"] as AccountStatus[]).map((value) => <option key={value}>{value}</option>)}</select></td><td className="px-4 py-4 text-slate-600">{item.last_login_at ? new Date(item.last_login_at).toLocaleString() : "Never"}</td></tr>)}</tbody></table></div>
        </div>
      )}
    </>
  );
}
