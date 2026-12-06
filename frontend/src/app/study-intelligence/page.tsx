"use client";

import { BarChart3, RefreshCw } from "lucide-react";
import { useEffect, useState } from "react";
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
import type { Cohort, JsonRecord } from "@/lib/types";

function JsonSection({ data }: { data: JsonRecord | JsonRecord[] | null }) {
  if (!data) return <EmptyState title="Analysis unavailable" description="Run the supported backend analysis or create the required records first." />;
  return <pre className="max-h-80 overflow-auto whitespace-pre-wrap rounded-lg bg-slate-50 p-4 text-xs leading-5 text-slate-700">{JSON.stringify(data, null, 2)}</pre>;
}

export default function StudyIntelligencePage() {
  const { selectedNctId, selectStudy } = useStudy();
  const [nctId, setNctId] = useState(selectedNctId);
  const [cohortId, setCohortId] = useState("");
  const [runId, setRunId] = useState(0);
  const [extractionVersion, setExtractionVersion] = useState(1);
  const [dashboard, setDashboard] = useState<JsonRecord | null>(null);
  const [sites, setSites] = useState<JsonRecord[]>([]);
  const [siteComparison, setSiteComparison] = useState<JsonRecord[]>([]);
  const [insights, setInsights] = useState<JsonRecord[]>([]);
  const [cohorts, setCohorts] = useState<Cohort[]>([]);
  const [runs, setRuns] = useState<JsonRecord[]>([]);
  const [loading, setLoading] = useState(false);
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  useEffect(() => {
    queueMicrotask(() => setNctId(selectedNctId));
  }, [selectedNctId]);
  useEffect(() => { api.synthetic.list().then((page) => setCohorts(page.items)).catch(() => undefined); }, []);

  async function load() {
    const normalized = nctId.toUpperCase();
    if (!/^NCT\d{8}$/.test(normalized)) {
      setError("Enter a valid NCT ID.");
      return;
    }
    setLoading(true);
    setError("");
    try {
      const results = await Promise.all([
        api.intelligence.dashboard(normalized),
        api.intelligence.sites(normalized),
        api.intelligence.compareSites(normalized),
        api.intelligence.insights(normalized),
        api.matching.list(normalized),
      ]);
      setDashboard(results[0]);
      setSites(results[1].items);
      setSiteComparison(results[2].items);
      setInsights(results[3].items);
      setRuns(results[4].items);
      setRunId(Number(results[4].items[0]?.matching_run_id ?? 0));
      setExtractionVersion(Number(results[4].items[0]?.extraction_version ?? 1));
      selectStudy(normalized);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Study intelligence could not be loaded.");
    } finally {
      setLoading(false);
    }
  }

  async function analyze(kind: "diversity" | "feasibility" | "protocol" | "insights") {
    setBusy(kind);
    setError("");
    try {
      if (kind === "diversity") await api.intelligence.analyzeDiversity({ nct_id: nctId.toUpperCase(), cohort_id: cohortId, matching_run_id: runId });
      if (kind === "feasibility") await api.intelligence.analyzeFeasibility({ nct_id: nctId.toUpperCase(), cohort_id: cohortId, matching_run_id: runId });
      if (kind === "protocol") await api.intelligence.analyzeProtocol({ nct_id: nctId.toUpperCase(), extraction_version: extractionVersion, matching_run_id: runId || null });
      if (kind === "insights") await api.intelligence.generateInsights(nctId.toUpperCase());
      setSuccess(`${kind} analysis was generated and saved.`);
      await load();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : `${kind} analysis failed.`);
    } finally {
      setBusy("");
    }
  }

  const diversity = dashboard?.diversity_analysis as JsonRecord | null;
  const feasibility = dashboard?.recruitment_feasibility as JsonRecord | null;
  const protocol = dashboard?.protocol_complexity as JsonRecord | null;
  const diversitySummary = diversity?.summary as JsonRecord | undefined;
  const dimensions = (diversitySummary?.dimensions ?? {}) as Record<string, JsonRecord>;

  return (
    <>
      <PageHeader title="Study intelligence" description="Read deterministic Module 6 analyses for synthetic representation, recruitment feasibility, site information, protocol complexity, and evidence-linked insights." />
      <Card title="Analysis source">
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4"><label className="text-sm font-medium text-slate-700">NCT ID<input className={`${inputClass} mt-1.5 uppercase`} value={nctId} onChange={(event) => setNctId(event.target.value)} /></label><label className="text-sm font-medium text-slate-700">Cohort<select className={`${inputClass} mt-1.5`} value={cohortId} onChange={(event) => setCohortId(event.target.value)}><option value="">Choose cohort</option>{cohorts.map((cohort) => <option key={String(cohort.cohort_id)} value={String(cohort.cohort_id)}>{String(cohort.cohort_id)}</option>)}</select></label><label className="text-sm font-medium text-slate-700">Matching run<select className={`${inputClass} mt-1.5`} value={runId} onChange={(event) => setRunId(Number(event.target.value))}><option value={0}>Choose saved run</option>{runs.map((run) => <option key={String(run.matching_run_id)} value={Number(run.matching_run_id)}>Run {String(run.matching_run_id)} · v{String(run.extraction_version)}</option>)}</select></label><button className={`${buttonClass} self-end`} onClick={() => void load()} disabled={loading}>Load intelligence</button></div>
        <div className="mt-4 flex flex-wrap gap-2"><button className={secondaryButtonClass} onClick={() => void analyze("diversity")} disabled={!cohortId || !runId || busy === "diversity"}><BarChart3 className="size-4" /> Analyze diversity</button><button className={secondaryButtonClass} onClick={() => void analyze("feasibility")} disabled={!cohortId || !runId || busy === "feasibility"}>Analyze feasibility</button><button className={secondaryButtonClass} onClick={() => void analyze("protocol")} disabled={!extractionVersion || busy === "protocol"}>Analyze protocol</button><button className={secondaryButtonClass} onClick={() => void analyze("insights")} disabled={busy === "insights"}><RefreshCw className="size-4" /> Generate insights</button></div>
      </Card>
      {error && <div className="mt-4"><ErrorState message={error} /></div>}
      {success && <div className="mt-4"><SuccessMessage>{success}</SuccessMessage></div>}
      {loading && <LoadingState label="Loading study intelligence..." />}
      {!loading && dashboard && (
        <>
          {(dashboard.data_quality_warnings as string[] | undefined)?.length ? <div className="mt-4 rounded-lg border border-amber-200 bg-amber-50 p-4 text-sm text-amber-900">{(dashboard.data_quality_warnings as string[]).join(" ")}</div> : null}
          <div className="mt-6 grid gap-6 xl:grid-cols-2">
            {Object.entries(dimensions).length ? Object.entries(dimensions).slice(0, 4).map(([name, dimension]) => <DistributionChart key={name} kind="pie" title={`${name.replaceAll("_", " ")} distribution`} description="Synthetic cohort analysis; missing values are not inferred." data={((dimension.categories as JsonRecord[] | undefined) ?? []).map((item) => ({ name: String(item.category ?? item.label), value: Number(item.count ?? 0) }))} />) : <Card title="Diversity analysis"><EmptyState title="No diversity analysis" /></Card>}
            <Card title="Recruitment feasibility" description="Coverage and review indicators from saved synthetic workflows."><JsonSection data={feasibility?.indicators as JsonRecord | null} /></Card>
            <Card title="Protocol complexity" description="Structural protocol analysis, review-required criteria, and complexity metrics."><JsonSection data={protocol?.metrics as JsonRecord | null} /></Card>
          </div>
          <Card className="mt-6" title="Site readiness" description="Information completeness only; this is not site approval or operational readiness.">
            {sites.length ? <div className="overflow-x-auto"><table className="w-full min-w-[760px] text-left text-sm"><thead className="border-b border-slate-200 text-xs uppercase text-slate-500"><tr><th className="py-3">Site</th><th className="py-3">Location</th><th className="py-3">Provenance</th><th className="py-3">Review notes</th></tr></thead><tbody>{sites.map((site) => <tr key={String(site.id)} className="border-b border-slate-100"><td className="py-3 font-medium">{String(site.facility_name)}</td><td className="py-3">{[site.city, site.region, site.country].filter(Boolean).join(", ") || "Unknown"}</td><td className="py-3">{String(site.provenance)}</td><td className="py-3 text-slate-500">{String(site.review_notes ?? "None")}</td></tr>)}</tbody></table></div> : <EmptyState title="No site profiles" />}
            {siteComparison.length > 0 && <details className="mt-4"><summary className="cursor-pointer text-sm font-medium text-teal-800">View site comparison</summary><JsonSection data={siteComparison} /></details>}
          </Card>
          <Card className="mt-6" title="Deterministic insights" description="Frontend does not create AI interpretations; every item below comes from Module 6.">
            {insights.length ? <div className="space-y-4">{insights.map((insight) => <div key={String(insight.id)} className="rounded-lg border border-slate-200 p-4"><div className="flex items-center justify-between gap-3"><Badge value={String(insight.severity ?? "INFO")} /><span className="font-mono text-xs">Source {String(insight.source_type ?? insight.source_id ?? "")}</span></div><p className="mt-3 font-semibold">{String(insight.title ?? insight.category ?? "Research insight")}</p><p className="mt-1 text-sm text-slate-700">{String(insight.description)}</p><dl className="mt-3 grid gap-3 text-sm md:grid-cols-2"><div><dt className="text-slate-500">Evidence</dt><dd className="break-words">{JSON.stringify(insight.evidence)}</dd></div><div><dt className="text-slate-500">Suggested action</dt><dd>{String(insight.suggested_research_action ?? insight.research_action ?? "")}</dd></div><div><dt className="text-slate-500">Limitation</dt><dd>{JSON.stringify(insight.limitations ?? insight.limitation)}</dd></div></dl></div>)}</div> : <EmptyState title="No generated insights" />}
          </Card>
        </>
      )}
    </>
  );
}
