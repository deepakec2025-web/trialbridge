"use client";

import { RefreshCw } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "@/lib/api-client";
import { useStudy } from "@/components/study-provider";
import { DistributionChart } from "@/components/data-chart";
import {
  buttonClass,
  Card,
  EmptyState,
  ErrorState,
  inputClass,
  LoadingState,
  PageHeader,
} from "@/components/ui";
import type { JsonRecord } from "@/lib/types";

export default function ReportsPage() {
  const { selectedNctId, selectStudy } = useStudy();
  const [nctId, setNctId] = useState(selectedNctId);
  const [report, setReport] = useState<JsonRecord | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  useEffect(() => {
    queueMicrotask(() => setNctId(selectedNctId));
  }, [selectedNctId]);

  async function generate() {
    const normalized = nctId.toUpperCase();
    if (!/^NCT\d{8}$/.test(normalized)) {
      setError("Enter a valid NCT ID.");
      return;
    }
    setLoading(true);
    setError("");
    try {
      const response = await api.operations.report(normalized);
      setReport(response.data);
      selectStudy(normalized);
    } catch (caught) {
      setReport(null);
      setError(caught instanceof Error ? caught.message : "Report generation failed.");
    } finally {
      setLoading(false);
    }
  }

  const funnelStages = ((report?.recruitment_funnel as JsonRecord | undefined)?.stages as JsonRecord[] | undefined) ?? [];

  return (
    <>
      <PageHeader title="Reports" description="Generate the consolidated JSON recruitment report calculated by Module 7. PDF and Excel export are intentionally not implemented because the repository does not provide a supported export backend." />
      <Card title="Select study">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end"><label className="flex-1 text-sm font-medium text-slate-700">NCT ID<input className={`${inputClass} mt-1.5 uppercase`} value={nctId} onChange={(event) => setNctId(event.target.value)} /></label><button className={buttonClass} onClick={() => void generate()} disabled={loading}><RefreshCw className="size-4" /> Generate report</button></div>
      </Card>
      {error && <div className="mt-4"><ErrorState message={error} /></div>}
      {loading && <LoadingState label="Generating consolidated report..." />}
      {!loading && report && (
        <div className="mt-6 space-y-6">
          <Card title={String((report.study_overview as JsonRecord)?.title ?? "Study report")} description={`${String(report.nct_id)} · Generated ${new Date(String(report.generated_at)).toLocaleString()}`}><dl className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">{Object.entries((report.study_overview as JsonRecord) ?? {}).slice(0, 8).map(([key, value]) => <div key={key}><dt className="text-xs uppercase text-slate-500">{key.replaceAll("_", " ")}</dt><dd className="mt-1 break-words text-sm font-medium">{Array.isArray(value) ? value.join(", ") : String(value ?? "Unavailable")}</dd></div>)}</dl></Card>
          <DistributionChart title="Recruitment funnel" description="Backend-calculated report stages." data={funnelStages.map((stage) => ({ name: String(stage.name).replaceAll("_", " "), value: Number(stage.count) }))} />
          <div className="grid gap-6 xl:grid-cols-2">
            <Card title="Matching summary"><ReportDetails value={report.matching_outcome_distribution as JsonRecord} /></Card>
            <Card title="Pre-screening status"><ReportDetails value={report.prescreening_status as JsonRecord} /></Card>
            <Card title="Human review workload"><ReportDetails value={report.human_review_workload as JsonRecord} /></Card>
            <Card title="Site readiness summary"><ReportDetails value={report.site_readiness_summary as JsonRecord} /></Card>
            <Card title="Recruitment bottlenecks"><ReportList value={report.recruitment_bottlenecks as JsonRecord[]} /></Card>
            <Card title="Open operational actions"><ReportList value={report.open_operational_actions as JsonRecord[]} /></Card>
          </div>
          <Card title="Study intelligence summary"><details><summary className="cursor-pointer text-sm font-semibold text-teal-800">Expand Module 6 summary</summary><ReportDetails value={report.module_6_summary as JsonRecord} /></details></Card>
          <Card title="Methodology and limitations"><ul className="list-disc space-y-2 pl-5 text-sm leading-6 text-slate-600">{((report.methodology_and_limitations as string[] | undefined) ?? []).map((item) => <li key={item}>{item}</li>)}</ul></Card>
          <Card title="Source references"><pre className="max-h-96 overflow-auto whitespace-pre-wrap rounded-lg bg-slate-950 p-4 text-xs leading-5 text-slate-100">{JSON.stringify(report.source_references, null, 2)}</pre></Card>
        </div>
      )}
    </>
  );
}

function ReportDetails({ value }: { value?: JsonRecord }) {
  if (!value || Object.keys(value).length === 0) return <EmptyState title="No report records" />;
  return <dl className="space-y-3">{Object.entries(value).map(([key, item]) => <div key={key} className="grid grid-cols-2 gap-3 border-b border-slate-100 pb-2 text-sm"><dt className="text-slate-500">{key.replaceAll("_", " ")}</dt><dd className="break-words font-medium">{typeof item === "object" ? JSON.stringify(item) : String(item)}</dd></div>)}</dl>;
}

function ReportList({ value }: { value?: JsonRecord[] }) {
  if (!value?.length) return <EmptyState title="No report items" />;
  return <div className="space-y-3">{value.map((item, index) => <details key={String(item.id ?? item.action_id ?? index)} className="rounded-lg border border-slate-200 p-4" open={index === 0}><summary className="cursor-pointer font-semibold">{String(item.title ?? item.category ?? item.description ?? `Item ${index + 1}`)}</summary><pre className="mt-3 max-h-56 overflow-auto whitespace-pre-wrap text-xs leading-5 text-slate-600">{JSON.stringify(item, null, 2)}</pre></details>)}</div>;
}
