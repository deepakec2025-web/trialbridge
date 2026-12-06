"use client";

import { ArrowRight, GitCompare, Plus, RefreshCw } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { api } from "@/lib/api-client";
import { useStudy } from "@/components/study-provider";
import { DistributionChart } from "@/components/data-chart";
import {
  Badge,
  buttonClass,
  Card,
  EmptyState,
  ErrorState,
  inputClass,
  LoadingState,
  PageHeader,
  secondaryButtonClass,
  SuccessMessage,
} from "@/components/ui";
import type { JsonRecord } from "@/lib/types";

const reviewStatuses = ["OPEN", "REVIEWED", "FURTHER_INVESTIGATION"];
const actionStatuses = ["OPEN", "IN_PROGRESS", "COMPLETED", "CANCELLED"];

export default function RecruitmentPage() {
  const { selectedNctId, selectStudy } = useStudy();
  const [nctId, setNctId] = useState(selectedNctId);
  const [workspace, setWorkspace] = useState<JsonRecord | null>(null);
  const [funnel, setFunnel] = useState<JsonRecord | null>(null);
  const [bottlenecks, setBottlenecks] = useState<JsonRecord | null>(null);
  const [queue, setQueue] = useState<JsonRecord[]>([]);
  const [actions, setActions] = useState<JsonRecord[]>([]);
  const [snapshots, setSnapshots] = useState<JsonRecord[]>([]);
  const [comparison, setComparison] = useState<JsonRecord | null>(null);
  const [previousSnapshot, setPreviousSnapshot] = useState(0);
  const [currentSnapshot, setCurrentSnapshot] = useState(0);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const [actionTitle, setActionTitle] = useState("");
  const [actionDescription, setActionDescription] = useState("");
  const [priority, setPriority] = useState("MEDIUM");
  const [dueDate, setDueDate] = useState("");

  useEffect(() => {
    queueMicrotask(() => setNctId(selectedNctId));
  }, [selectedNctId]);

  async function load() {
    const normalized = nctId.toUpperCase();
    if (!/^NCT\d{8}$/.test(normalized)) {
      setError("Enter an NCT ID in the form NCT followed by eight digits.");
      return;
    }
    setLoading(true);
    setError("");
    try {
      const results = await Promise.all([
        api.operations.workspace(normalized),
        api.operations.funnel(normalized),
        api.operations.bottlenecks(normalized),
        api.operations.queue(normalized),
        api.operations.actions(normalized),
        api.operations.snapshots(normalized),
      ]);
      setWorkspace(results[0].data);
      setFunnel(results[1].data);
      const latest = results[2].items[0];
      setBottlenecks(latest ?? null);
      setQueue(results[3].items);
      setActions(results[4].items);
      setSnapshots(results[5].items);
      setPreviousSnapshot(Number(results[5].items[1]?.id ?? 0));
      setCurrentSnapshot(Number(results[5].items[0]?.id ?? 0));
      selectStudy(normalized);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Recruitment operations could not be loaded.");
    } finally {
      setLoading(false);
    }
  }

  async function analyze() {
    setBusy(true);
    setError("");
    try {
      const result = await api.operations.analyzeBottlenecks(nctId.toUpperCase());
      setBottlenecks(result.data);
      setSuccess("Bottleneck analysis was generated and saved.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Bottleneck analysis failed.");
    } finally {
      setBusy(false);
    }
  }

  async function updateQueue(id: number, status: string) {
    setBusy(true);
    try {
      await api.operations.updateQueueStatus(id, { status, note: `Status updated to ${status} in demo workflow.` });
      setSuccess(`Queue item ${id} updated.`);
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Queue update failed.");
    } finally {
      setBusy(false);
    }
  }

  async function createAction(event: FormEvent) {
    event.preventDefault();
    if (!actionTitle.trim() || !actionDescription.trim()) return;
    setBusy(true);
    try {
      await api.operations.createAction({
        nct_id: nctId.toUpperCase(),
        title: actionTitle,
        description: actionDescription,
        priority,
        due_date: dueDate ? new Date(`${dueDate}T23:59:59`).toISOString() : null,
        evidence_references: [],
      });
      setActionTitle("");
      setActionDescription("");
      setDueDate("");
      setSuccess("Recruitment action created.");
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Action creation failed.");
    } finally {
      setBusy(false);
    }
  }

  async function updateAction(id: number, status: string) {
    setBusy(true);
    try {
      await api.operations.updateActionStatus(id, { status, note: `Status changed to ${status}.` });
      setSuccess(`Action ${id} updated.`);
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Action update failed.");
    } finally {
      setBusy(false);
    }
  }

  async function snapshot() {
    setBusy(true);
    try {
      await api.operations.createSnapshot(nctId.toUpperCase(), `Operations snapshot ${new Date().toISOString()}`);
      setSuccess("Recruitment snapshot saved.");
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Snapshot creation failed.");
    } finally {
      setBusy(false);
    }
  }

  async function compare() {
    if (!previousSnapshot || !currentSnapshot || previousSnapshot === currentSnapshot) {
      setError("Select two different snapshots.");
      return;
    }
    setBusy(true);
    try {
      const result = await api.operations.compareSnapshots(previousSnapshot, currentSnapshot);
      setComparison(result.data);
      setSuccess("Snapshot comparison generated.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Snapshot comparison failed.");
    } finally {
      setBusy(false);
    }
  }

  const stages = (funnel?.stages as JsonRecord[] | undefined) ?? [];
  const cohort = workspace?.synthetic_cohort as JsonRecord | undefined;
  const workflow = workspace?.recruitment_workflow as JsonRecord | undefined;
  const resultItems = (bottlenecks?.items ?? bottlenecks?.results) as JsonRecord[] | undefined;

  return (
    <>
      <PageHeader title="Recruitment operations" description="Inspect the backend-calculated synthetic recruitment workspace, act on reviewer queues, and track auditable operational actions." />
      <Card>
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end"><label className="flex-1 text-sm font-medium text-slate-700">NCT ID<input className={`${inputClass} mt-1.5 uppercase`} value={nctId} onChange={(event) => setNctId(event.target.value)} placeholder="NCT12345678" /></label><button className={buttonClass} onClick={() => void load()} disabled={loading}>Load workspace</button><button className={secondaryButtonClass} onClick={() => void analyze()} disabled={busy || !workspace}><RefreshCw className="size-4" /> Analyze bottlenecks</button></div>
      </Card>
      {error && <div className="mt-4"><ErrorState message={error} /></div>}
      {success && <div className="mt-4"><SuccessMessage>{success}</SuccessMessage></div>}
      {loading && <LoadingState label="Loading recruitment workspace..." />}
      {!loading && workspace && (
        <>
          <div className="mt-6 grid gap-6 xl:grid-cols-3">
            <Card title="Study and cohort" description={String((workspace.study as JsonRecord)?.nct_id ?? "")}>
              <dl className="space-y-3 text-sm">
                <div><dt className="text-slate-500">Title</dt><dd className="font-medium">{String((workspace.study as JsonRecord)?.title ?? "Unavailable")}</dd></div>
                <div><dt className="text-slate-500">Cohorts</dt><dd>{String((cohort?.cohort_ids as string[] | undefined)?.join(", ") || "Unavailable")}</dd></div>
                <div><dt className="text-slate-500">Profiles assessed</dt><dd>{String(cohort?.assessed ?? 0)}</dd></div>
                <div><dt className="text-slate-500">Scope rule</dt><dd className="text-xs leading-5">{String(workspace.scope_rule ?? "")}</dd></div>
              </dl>
            </Card>
            <DistributionChart title="Matching results" description="Latest saved matching distribution from the workspace." data={["potential_matches", "not_matched", "needs_review", "not_yet_assessed"].map((name) => ({ name: name.replaceAll("_", " "), value: Number(cohort?.[name] ?? 0) }))} kind="pie" />
            <DistributionChart title="Workflow distribution" description="Saved simulated recruitment statuses." data={Object.entries((workflow?.counts as JsonRecord | undefined) ?? {}).map(([name, value]) => ({ name: name.replaceAll("_", " "), value: Number(value) }))} />
          </div>
          <Card className="mt-6" title="Recruitment funnel" description="Backend-calculated stages; unavailable source stages remain unavailable.">
            {stages.length ? <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-4">{stages.map((stage) => <div key={String(stage.name)} className="rounded-lg border border-slate-200 p-4"><div className="flex items-center justify-between"><p className="text-xs font-medium uppercase text-slate-500">{String(stage.name).replaceAll("_", " ")}</p><ArrowRight className="size-4 text-slate-300" /></div><p className="mt-3 text-2xl font-semibold">{String(stage.count)}</p><p className="mt-1 text-xs text-slate-500">{stage.percentage === null || stage.percentage === undefined ? "No denominator" : `${stage.percentage}%`} · {String(stage.availability)}</p></div>)}</div> : <EmptyState title="No funnel records" />}
          </Card>
          <Card className="mt-6" title="Bottlenecks" description="Deterministic Module 7 findings with evidence and human-review action.">
            {resultItems?.length ? <div className="space-y-4">{resultItems.map((item) => <div key={String(item.bottleneck_id ?? item.id)} className="rounded-lg border border-slate-200 p-4"><div className="flex items-center justify-between gap-3"><Badge value={String(item.severity)} /><span className="text-xs text-slate-500">{String(item.source_module ?? "")}</span></div><p className="mt-3 font-semibold">{String(item.category).replaceAll("_", " ")}</p><p className="mt-1 text-sm text-slate-600">{String(item.description)}</p><dl className="mt-3 grid gap-3 text-sm md:grid-cols-2"><div><dt className="text-slate-500">Evidence count</dt><dd>{String(item.evidence_count)}</dd></div><div><dt className="text-slate-500">Supporting IDs</dt><dd>{String((item.supporting_record_ids as unknown[] | undefined)?.join(", ") ?? "")}</dd></div><div><dt className="text-slate-500">Detection rule</dt><dd>{String(item.detection_rule ?? "")}</dd></div><div><dt className="text-slate-500">Suggested review</dt><dd>{String(item.suggested_human_action ?? "")}</dd></div></dl></div>)}</div> : <EmptyState title="No saved bottlenecks" description="Run a bottleneck analysis to create a backend record." />}
          </Card>
          <div className="mt-6 grid gap-6 xl:grid-cols-2">
            <Card title="Reviewer work queue" description={`${queue.length} visible items`}>
              {queue.length ? <div className="space-y-3">{queue.map((item) => <div key={String(item.id)} className="rounded-lg border border-slate-200 p-4"><div className="flex flex-wrap items-center justify-between gap-2"><Badge value={String(item.priority)} /><span className="font-mono text-xs">#{String(item.id)} · {String(item.nct_id)}</span></div><p className="mt-2 text-sm font-medium">{String(item.reason)}</p><p className="mt-1 text-xs text-slate-500">Patient: {String(item.synthetic_patient_id ?? "Not applicable")} · {String(item.item_category)}</p><div className="mt-3 grid gap-3 sm:grid-cols-2"><select className={inputClass} value={String(item.review_status)} onChange={(event) => void updateQueue(Number(item.id), event.target.value)} disabled={busy}>{reviewStatuses.map((status) => <option key={status}>{status}</option>)}</select><span className="py-2 text-xs text-slate-500">Created {new Date(String(item.created_at)).toLocaleDateString()}</span></div></div>)}</div> : <EmptyState title="Review queue is empty" />}
            </Card>
            <Card title="Recruitment action tracker" description={`${actions.length} saved actions`}>
              <form onSubmit={createAction} className="mb-5 grid gap-3 rounded-lg bg-slate-50 p-4"><input className={inputClass} value={actionTitle} onChange={(event) => setActionTitle(event.target.value)} placeholder="Action title" aria-label="Action title" required /><textarea className={`${inputClass} min-h-20`} value={actionDescription} onChange={(event) => setActionDescription(event.target.value)} placeholder="Action description" aria-label="Action description" required /><div className="grid grid-cols-2 gap-3"><select className={inputClass} value={priority} onChange={(event) => setPriority(event.target.value)} aria-label="Priority">{["LOW", "MEDIUM", "HIGH"].map((item) => <option key={item}>{item}</option>)}</select><input className={inputClass} type="date" value={dueDate} onChange={(event) => setDueDate(event.target.value)} aria-label="Due date" /></div><button className={buttonClass} disabled={busy}><Plus className="size-4" /> Create action</button></form>
              {actions.length ? <div className="space-y-3">{actions.map((action) => <div key={String(action.id)} className="rounded-lg border border-slate-200 p-4"><div className="flex justify-between gap-3"><p className="font-semibold">{String(action.title)}</p><Badge value={String(action.priority)} /></div><p className="mt-1 text-sm text-slate-600">{String(action.description)}</p><p className="mt-2 text-xs text-slate-500">Due {action.due_date ? new Date(String(action.due_date)).toLocaleDateString() : "Not set"}</p><select className={`${inputClass} mt-3`} value={String(action.status)} onChange={(event) => void updateAction(Number(action.id), event.target.value)} disabled={busy}>{actionStatuses.map((status) => <option key={status}>{status}</option>)}</select></div>)}</div> : <EmptyState title="No actions yet" />}
            </Card>
          </div>
          <Card className="mt-6" title="Snapshot comparison" description="Create immutable backend snapshots and compare exactly two distinct snapshots.">
            <div className="grid gap-4 md:grid-cols-[auto_1fr_1fr_auto]"><button className={secondaryButtonClass} onClick={() => void snapshot()} disabled={busy}><Plus className="size-4" /> Save snapshot</button><select className={inputClass} value={previousSnapshot} onChange={(event) => setPreviousSnapshot(Number(event.target.value))} aria-label="Previous snapshot"><option value={0}>Previous snapshot</option>{snapshots.map((item) => <option key={String(item.id)} value={Number(item.id)}>#{String(item.id)} · {String(item.label ?? "No label")}</option>)}</select><select className={inputClass} value={currentSnapshot} onChange={(event) => setCurrentSnapshot(Number(event.target.value))} aria-label="Current snapshot"><option value={0}>Current snapshot</option>{snapshots.map((item) => <option key={String(item.id)} value={Number(item.id)}>#{String(item.id)} · {String(item.label ?? "No label")}</option>)}</select><button className={buttonClass} onClick={() => void compare()} disabled={busy}><GitCompare className="size-4" /> Compare</button></div>
            {comparison && <pre className="mt-4 max-h-80 overflow-auto rounded-lg bg-slate-950 p-4 text-xs text-slate-100">{JSON.stringify(comparison, null, 2)}</pre>}
          </Card>
        </>
      )}
    </>
  );
}
