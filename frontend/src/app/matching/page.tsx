"use client";

import { Play, ShieldAlert } from "lucide-react";
import { useEffect, useState } from "react";
import { api } from "@/lib/api-client";
import { useStudy } from "@/components/study-provider";
import {
  Badge,
  buttonClass,
  Card,
  EmptyState,
  ErrorState,
  inputClass,
  LoadingState,
  PageHeader,
  SuccessMessage,
} from "@/components/ui";
import type { Cohort, CriteriaExtraction, MatchingRun, Page, Patient, PatientMatch } from "@/lib/types";

export default function MatchingPage() {
  const { selectedNctId, selectStudy } = useStudy();
  const [nctId, setNctId] = useState(selectedNctId);
  const [cohorts, setCohorts] = useState<Page<Cohort> | null>(null);
  const [cohortId, setCohortId] = useState("");
  const [patients, setPatients] = useState<Patient[]>([]);
  const [extraction, setExtraction] = useState<CriteriaExtraction | null>(null);
  const [run, setRun] = useState<MatchingRun | null>(null);
  const [selectedPatient, setSelectedPatient] = useState<PatientMatch | null>(null);
  const [selectedIds, setSelectedIds] = useState<string[]>([]);
  const [loading, setLoading] = useState(false);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  useEffect(() => {
    queueMicrotask(() => setNctId(selectedNctId));
  }, [selectedNctId]);
  useEffect(() => { api.synthetic.list().then(setCohorts).catch((caught) => setError(caught instanceof Error ? caught.message : "Cohorts failed to load.")); }, []);

  async function prepare() {
    if (!/^NCT\d{8}$/.test(nctId.toUpperCase()) || !cohortId) {
      setError("Select a valid NCT ID and synthetic cohort.");
      return;
    }
    setLoading(true);
    setError("");
    try {
      const normalized = nctId.toUpperCase();
      const [criteria, cohortPatients] = await Promise.all([
        api.criteria.get(normalized),
        api.synthetic.patients(cohortId),
      ]);
      setExtraction(criteria);
      setPatients(cohortPatients.items);
      setSelectedIds(cohortPatients.items.map((patient) => patient.patient_id));
      selectStudy(normalized);
    } catch (caught) {
      setExtraction(null);
      setPatients([]);
      setError(caught instanceof Error ? caught.message : "Matching inputs could not be loaded.");
    } finally {
      setLoading(false);
    }
  }

  async function startRun() {
    if (!extraction || !selectedIds.length) return;
    setRunning(true);
    setError("");
    setSuccess("");
    try {
      const result = await api.matching.run({
        nct_id: nctId.toUpperCase(),
        extraction_version: extraction.extraction_version,
        patient_ids: selectedIds,
      });
      setRun(result);
      setSelectedPatient(result.patient_results[0] ?? null);
      setSuccess(`Matching run ${result.matching_run_id} was saved by the backend.`);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Matching run failed.");
    } finally {
      setRunning(false);
    }
  }

  return (
    <>
      <PageHeader title="Patient matching" description="Run the explainable deterministic backend evaluator against a saved trial extraction and synthetic cohort. TrialBridge never recalculates matching in the browser." />
      <div className="mb-6 flex items-start gap-3 rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900"><ShieldAlert className="mt-0.5 size-5 shrink-0" /><p><strong>POTENTIAL_MATCH does not mean confirmed eligible.</strong> Results are experimental research support using synthetic data and are not clinical decisions.</p></div>
      <Card title="Matching inputs">
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-[1fr_1fr_auto]">
          <label className="text-sm font-medium text-slate-700">NCT ID<input className={`${inputClass} mt-1.5 uppercase`} value={nctId} onChange={(event) => setNctId(event.target.value)} placeholder="NCT12345678" /></label>
          <label className="text-sm font-medium text-slate-700">Synthetic cohort<select className={`${inputClass} mt-1.5`} value={cohortId} onChange={(event) => setCohortId(event.target.value)}><option value="">Choose a cohort</option>{cohorts?.items.map((cohort) => <option key={cohort.cohort_id} value={cohort.cohort_id}>{cohort.cohort_id} · {cohort.scenario} · {cohort.generated_patient_count}</option>)}</select></label>
          <button className={`${buttonClass} self-end`} onClick={() => void prepare()} disabled={loading}>Load inputs</button>
        </div>
      </Card>
      {error && <div className="mt-4"><ErrorState message={error} /></div>}
      {success && <div className="mt-4"><SuccessMessage>{success}</SuccessMessage></div>}
      {loading && <LoadingState label="Loading matching inputs..." />}
      {!loading && extraction && (
        <Card className="mt-6" title="Profiles selected for backend evaluation" description={`${patients.length} profiles · extraction v${extraction.extraction_version}`}>
          <div className="mb-4 flex items-center justify-between gap-3">
            <button className="text-sm font-medium text-teal-700" onClick={() => setSelectedIds(selectedIds.length === patients.length ? [] : patients.map((item) => item.patient_id))}>{selectedIds.length === patients.length ? "Clear selection" : "Select all"}</button>
            <button className={buttonClass} onClick={() => void startRun()} disabled={running || !selectedIds.length}><Play className="size-4" /> Run matching</button>
          </div>
          <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
            {patients.map((patient) => <label key={patient.patient_id} className="flex items-center gap-3 rounded-lg border border-slate-200 p-3 text-sm"><input type="checkbox" checked={selectedIds.includes(patient.patient_id)} onChange={(event) => setSelectedIds((current) => event.target.checked ? [...current, patient.patient_id] : current.filter((id) => id !== patient.patient_id))} /><span className="min-w-0"><span className="block truncate font-mono text-xs text-teal-800">{patient.patient_id}</span><span className="text-slate-500">Age {patient.age}</span></span></label>)}
          </div>
        </Card>
      )}
      {run && (
        <div className="mt-6 space-y-6">
          <Card title={`Run ${run.matching_run_id}`} description={`${run.patient_count} profiles · ${run.criteria_count} criteria · engine ${run.matching_engine_version}`}>
            <div className="grid gap-3 sm:grid-cols-3">{Object.entries(run.overall_counts).map(([label, value]) => <div key={label} className="rounded-lg bg-slate-50 p-4"><p className="text-xs text-slate-500">{label.replaceAll("_", " ")}</p><p className="mt-1 text-2xl font-semibold">{value}</p></div>)}</div>
          </Card>
          <div className="grid gap-6 xl:grid-cols-[.45fr_1.55fr]">
            <Card title="Patient results">
              <div className="space-y-2">{run.patient_results.map((patient) => <button key={patient.patient_result_id} onClick={() => setSelectedPatient(patient)} className={`w-full rounded-lg border p-3 text-left ${selectedPatient?.patient_result_id === patient.patient_result_id ? "border-teal-500 bg-teal-50" : "border-slate-200"}`}><p className="font-mono text-xs text-teal-800">{patient.patient_id}</p><div className="mt-2"><Badge value={patient.overall_classification} /></div></button>)}</div>
            </Card>
            <Card title={selectedPatient?.patient_id ?? "Criterion-level explanation"} description={selectedPatient?.overall_reason}>
              {!selectedPatient ? <EmptyState title="Select a patient result" /> : <div className="space-y-4">{selectedPatient.criterion_results.map((criterion) => <div key={criterion.criterion_result_id} className="rounded-lg border border-slate-200 p-4"><div className="flex flex-wrap justify-between gap-2"><Badge value={criterion.status} /><span className="text-xs text-slate-500">{criterion.clinical_category}</span></div><p className="mt-3 font-medium leading-6">{criterion.original_text}</p><dl className="mt-3 grid gap-3 text-sm sm:grid-cols-2 lg:grid-cols-4"><div><dt className="text-slate-500">Patient value</dt><dd>{criterion.patient_value ?? "Unavailable"} {criterion.patient_unit ?? ""}</dd></div><div><dt className="text-slate-500">Required</dt><dd>{criterion.criterion_threshold ?? "Unavailable"} {criterion.comparison_operator ?? ""}</dd></div><div><dt className="text-slate-500">Method</dt><dd>{criterion.evaluation_method}</dd></div><div><dt className="text-slate-500">Review reason</dt><dd>{criterion.review_reason ?? "None"}</dd></div></dl><p className="mt-3 rounded-lg bg-slate-50 p-3 text-sm text-slate-600">{criterion.explanation}</p></div>)}</div>}
            </Card>
          </div>
        </div>
      )}
    </>
  );
}
