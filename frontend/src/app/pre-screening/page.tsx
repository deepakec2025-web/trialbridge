"use client";

import { CheckCircle2, Plus, Send } from "lucide-react";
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
  secondaryButtonClass,
  SuccessMessage,
} from "@/components/ui";
import type {
  Assessment,
  MatchingRunListItem,
  PrescreeningResponse,
  Question,
  Questionnaire,
} from "@/lib/types";

function ResponseControl({
  question,
  value,
  onChange,
}: {
  question: Question;
  value: unknown;
  onChange: (value: unknown) => void;
}) {
  if (question.response_type === "SINGLE_SELECT" || question.response_type === "YES_NO_UNKNOWN") {
    return <select className={inputClass} value={String(value ?? "")} onChange={(event) => onChange(event.target.value)}><option value="">Choose response</option>{(question.response_options ?? ["YES", "NO", "UNKNOWN"]).map((option) => <option key={option}>{option}</option>)}</select>;
  }
  if (question.response_type === "MULTI_SELECT") {
    return <select multiple className={`${inputClass} min-h-24`} value={Array.isArray(value) ? value.map(String) : []} onChange={(event) => onChange(Array.from(event.target.selectedOptions, (option) => option.value))}>{question.response_options?.map((option) => <option key={option}>{option}</option>)}</select>;
  }
  if (question.response_type === "NUMERIC") {
    return <input className={inputClass} type="number" value={String(value ?? "")} onChange={(event) => onChange(event.target.value === "" ? null : Number(event.target.value))} />;
  }
  if (question.response_type === "DATE") {
    return <input className={inputClass} type="date" value={String(value ?? "")} onChange={(event) => onChange(event.target.value)} />;
  }
  if (question.response_type === "NOT_APPLICABLE") return <p className="text-sm text-slate-500">Not applicable.</p>;
  return <textarea className={`${inputClass} min-h-20`} value={String(value ?? "")} onChange={(event) => onChange(event.target.value)} />;
}

export default function PreScreeningPage() {
  const { selectedNctId, selectStudy } = useStudy();
  const [nctId, setNctId] = useState(selectedNctId);
  const [patientId, setPatientId] = useState("");
  const [runs, setRuns] = useState<MatchingRunListItem[]>([]);
  const [runId, setRunId] = useState(0);
  const [questionnaires, setQuestionnaires] = useState<Questionnaire[]>([]);
  const [selected, setSelected] = useState<Questionnaire | null>(null);
  const [responses, setResponses] = useState<Record<number, PrescreeningResponse>>({});
  const [values, setValues] = useState<Record<number, unknown>>({});
  const [assessments, setAssessments] = useState<Assessment[]>([]);
  const [currentAssessment, setCurrentAssessment] = useState<Assessment | null>(null);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState<number | "generate" | "assess" | null>(null);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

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
      const [runPage, questionnairePage, assessmentPage] = await Promise.all([
        api.matching.list(normalized),
        api.prescreening.list(normalized, patientId || undefined),
        api.prescreening.assessments(normalized),
      ]);
      setRuns(runPage.items);
      setQuestionnaires(questionnairePage.items);
      setAssessments(assessmentPage.items);
      setRunId(runPage.items[0]?.matching_run_id ?? 0);
      setSelected(questionnairePage.items[0] ?? null);
      if (questionnairePage.items[0]) await loadResponses(questionnairePage.items[0].questionnaire_id);
      selectStudy(normalized);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Pre-screening records could not be loaded.");
    } finally {
      setLoading(false);
    }
  }

  async function loadResponses(questionnaireId: number) {
    const page = await api.prescreening.responses(questionnaireId);
    setResponses(Object.fromEntries(page.items.map((item) => [item.question_id, item])));
    setValues(Object.fromEntries(page.items.map((item) => [item.question_id, item.response_value])));
  }

  async function generate() {
    if (!runId || !patientId) {
      setError("Choose a saved matching run and enter a synthetic patient ID from that run.");
      return;
    }
    setSaving("generate");
    setError("");
    try {
      const questionnaire = await api.prescreening.generate({
        nct_id: nctId.toUpperCase(),
        synthetic_patient_id: patientId,
        matching_run_id: runId,
      });
      setSelected(questionnaire);
      setQuestionnaires((current) => [questionnaire, ...current]);
      setResponses({});
      setValues({});
      setSuccess(`Questionnaire version ${questionnaire.questionnaire_version} was generated.`);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Questionnaire generation failed.");
    } finally {
      setSaving(null);
    }
  }

  async function saveResponse(question: Question) {
    if (!selected) return;
    setSaving(question.question_id);
    setError("");
    try {
      const value = values[question.question_id];
      const body = {
        question_id: question.question_id,
        response_status: value === undefined || value === null || value === "" ? "NOT_ANSWERED" : "ANSWERED",
        response_value: value,
        change_reason: responses[question.question_id] ? "Updated simulated questionnaire response." : undefined,
      };
      const existing = responses[question.question_id];
      const response = existing
        ? await api.prescreening.updateResponse(existing.response_id, {
            response_status: body.response_status,
            response_value: body.response_value,
            change_reason: body.change_reason,
          })
        : await api.prescreening.respond(selected.questionnaire_id, body);
      setResponses((current) => ({ ...current, [question.question_id]: response }));
      setSuccess(`Response for question ${question.question_id} was saved.`);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Response was not saved.");
    } finally {
      setSaving(null);
    }
  }

  async function assess() {
    if (!selected) return;
    setSaving("assess");
    setError("");
    try {
      const assessment = await api.prescreening.assess(selected.questionnaire_id);
      setCurrentAssessment(assessment);
      setAssessments((current) => [assessment, ...current]);
      setSuccess(`Assessment version ${assessment.assessment_version} was saved.`);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Assessment failed.");
    } finally {
      setSaving(null);
    }
  }

  return (
    <>
      <PageHeader title="Pre-screening" description="Generate and complete a simulated questionnaire for a synthetic patient. This workflow cannot send invitations or communicate with real people." />
      <div className="mb-6 rounded-xl border border-sky-200 bg-sky-50 p-4 text-sm text-sky-900">
        <strong>Simulated pre-screening workflow only.</strong> Responses are fictional, are not clinical evidence, and do not establish eligibility or consent.
      </div>
      <Card title="Select simulated workflow source">
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-[1fr_1fr_1fr_auto]">
          <label className="text-sm font-medium text-slate-700">NCT ID<input className={`${inputClass} mt-1.5 uppercase`} value={nctId} onChange={(event) => setNctId(event.target.value)} placeholder="NCT12345678" /></label>
          <label className="text-sm font-medium text-slate-700">Synthetic patient ID<input className={`${inputClass} mt-1.5`} value={patientId} onChange={(event) => setPatientId(event.target.value)} placeholder="SYN-PAT-..." /></label>
          <label className="text-sm font-medium text-slate-700">Matching run<select className={`${inputClass} mt-1.5`} value={runId} onChange={(event) => setRunId(Number(event.target.value))}><option value={0}>Choose saved run</option>{runs.map((run) => <option key={run.matching_run_id} value={run.matching_run_id}>Run {run.matching_run_id} · {run.patient_count} patients</option>)}</select></label>
          <button className={`${buttonClass} self-end`} onClick={() => void load()} disabled={loading}>Load records</button>
        </div>
        <button className={`${secondaryButtonClass} mt-4`} onClick={() => void generate()} disabled={saving === "generate" || !runId}><Plus className="size-4" /> Generate questionnaire</button>
      </Card>
      {error && <div className="mt-4"><ErrorState message={error} /></div>}
      {success && <div className="mt-4"><SuccessMessage>{success}</SuccessMessage></div>}
      {loading && <LoadingState label="Loading questionnaires..." />}
      {!loading && (
        <div className="mt-6 grid gap-6 xl:grid-cols-[.45fr_1.55fr]">
          <Card title="Questionnaire history" description={`${questionnaires.length} saved questionnaires`}>
            <div className="max-h-[640px] space-y-2 overflow-y-auto">
              {questionnaires.length ? questionnaires.map((questionnaire) => <button key={questionnaire.questionnaire_id} className={`w-full rounded-lg border p-3 text-left ${selected?.questionnaire_id === questionnaire.questionnaire_id ? "border-teal-500 bg-teal-50" : "border-slate-200"}`} onClick={() => { setSelected(questionnaire); void loadResponses(questionnaire.questionnaire_id); }}><p className="font-semibold">Questionnaire {questionnaire.questionnaire_id}</p><p className="mt-1 font-mono text-xs text-teal-800">{questionnaire.synthetic_patient_id}</p><p className="mt-1 text-xs text-slate-500">v{questionnaire.questionnaire_version} · {questionnaire.questions.length} questions</p></button>) : <EmptyState title="No questionnaires" />}
            </div>
          </Card>
          <div className="space-y-6">
            <Card
              title={selected ? `Questionnaire ${selected.questionnaire_id}` : "Questionnaire"}
              description={selected ? `Version ${selected.questionnaire_version} · ${selected.questions.length} questions` : "Select or generate a questionnaire."}
              action={selected ? <button className={buttonClass} onClick={() => void assess()} disabled={saving === "assess"}><CheckCircle2 className="size-4" /> Assess</button> : undefined}
            >
              {!selected ? <EmptyState title="No questionnaire selected" /> : <div className="space-y-5">{selected.questions.map((question) => <div key={question.question_id} className="rounded-lg border border-slate-200 p-4"><div className="flex flex-wrap items-center justify-between gap-2"><p className="text-xs font-semibold uppercase tracking-wide text-teal-700">{question.category}</p>{question.manual_review_required && <Badge value="NEEDS_REVIEW" />}</div><p className="mt-2 font-medium leading-6">{question.display_question}</p>{question.review_reason && <p className="mt-1 text-xs text-amber-700">{question.review_reason}</p>}<div className="mt-3 grid gap-3 sm:grid-cols-[1fr_auto]"><ResponseControl question={question} value={values[question.question_id]} onChange={(value) => setValues((current) => ({ ...current, [question.question_id]: value }))} /><button className={secondaryButtonClass} onClick={() => void saveResponse(question)} disabled={saving === question.question_id}><Send className="size-4" /> Save response</button></div>{responses[question.question_id] && <p className="mt-2 text-xs text-emerald-700">Saved · {responses[question.question_id].response_status} · v{responses[question.question_id].response_version}</p>}</div>)}</div>}
            </Card>
            {(currentAssessment || assessments.length > 0) && (
              <Card title="Consistency assessment" description={currentAssessment ? `Assessment v${currentAssessment.assessment_version}` : `${assessments.length} saved assessments`}>
                <div className="space-y-3">
                  {(currentAssessment?.results ?? assessments[0]?.results ?? []).map((result) => <div key={result.result_id} className="rounded-lg border border-slate-200 p-4"><div className="flex items-center justify-between gap-3"><Badge value={result.assessment_status} /><span className="text-xs text-slate-500">{result.review_required ? "Review required" : "No review flag"}</span></div><p className="mt-2 text-sm font-medium">{result.original_criterion_text}</p><p className="mt-2 text-sm text-slate-600">{result.explanation}</p></div>)}
                </div>
              </Card>
            )}
          </div>
        </div>
      )}
    </>
  );
}
