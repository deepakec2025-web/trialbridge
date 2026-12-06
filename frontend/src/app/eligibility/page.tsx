"use client";

import { RefreshCw, Save } from "lucide-react";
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
import type { CriteriaExtraction, Criterion, ExtractionHistory } from "@/lib/types";

function CriterionCard({
  criterion,
  onUpdated,
}: {
  criterion: Criterion;
  onUpdated: () => void;
}) {
  const [status, setStatus] = useState(criterion.review_status);
  const [note, setNote] = useState(criterion.reviewer_note ?? "");
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");

  async function save() {
    setSaving(true);
    setMessage("");
    try {
      await api.criteria.review(criterion.criterion_id, {
        review_status: status,
        reviewer_note: note || undefined,
      });
      setMessage("Review status saved.");
      onUpdated();
    } catch (caught) {
      setMessage(caught instanceof Error ? caught.message : "Review update failed.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="rounded-lg border border-slate-200 p-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex gap-2">
          <Badge value={criterion.criterion_type} />
          <Badge value={criterion.review_status} />
        </div>
        <span className="text-xs text-slate-500">Confidence {(criterion.confidence * 100).toFixed(0)}%</span>
      </div>
      <p className="mt-3 text-sm font-medium leading-6 text-slate-900">{criterion.normalized_text}</p>
      <details className="mt-2 text-sm">
        <summary className="cursor-pointer text-slate-600">Original criterion and extraction details</summary>
        <div className="mt-2 space-y-2 border-l-2 border-slate-200 pl-3 text-slate-600">
          <p>{criterion.original_text}</p>
          <p>Category: {criterion.category}</p>
          <p>Value/operator: {criterion.extracted_value ?? "Unavailable"} {criterion.operator ?? ""} {criterion.unit ?? ""}</p>
          <p>Reason: {criterion.review_reason || "None"}</p>
        </div>
      </details>
      <div className="mt-4 grid gap-3 lg:grid-cols-[190px_1fr_auto]">
        <select className={inputClass} value={status} onChange={(event) => setStatus(event.target.value as typeof status)} aria-label="Review status">
          <option value="AUTO_EXTRACTED">Auto extracted</option>
          <option value="NEEDS_REVIEW">Needs review</option>
          <option value="REJECTED">Rejected</option>
        </select>
        <input className={inputClass} value={note} onChange={(event) => setNote(event.target.value)} placeholder="Reviewer note" aria-label="Reviewer note" />
        <button className={secondaryButtonClass} onClick={save} disabled={saving}>
          <Save className="size-4" /> Save
        </button>
      </div>
      {message && <p className="mt-2 text-xs text-slate-600">{message}</p>}
    </div>
  );
}

export default function EligibilityPage() {
  const { selectedNctId, selectStudy } = useStudy();
  const [nctId, setNctId] = useState(selectedNctId);
  const [extraction, setExtraction] = useState<CriteriaExtraction | null>(null);
  const [history, setHistory] = useState<ExtractionHistory | null>(null);
  const [cleaned, setCleaned] = useState("");
  const [loading, setLoading] = useState(false);
  const [extracting, setExtracting] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  useEffect(() => {
    queueMicrotask(() => setNctId(selectedNctId));
  }, [selectedNctId]);

  async function load(id = nctId) {
    if (!/^NCT\d{8}$/.test(id.toUpperCase())) {
      setError("Enter an NCT ID in the form NCT followed by eight digits.");
      return;
    }
    setLoading(true);
    setError("");
    setSuccess("");
    try {
      const normalized = id.toUpperCase();
      const [criteria, historyResult, eligibility] = await Promise.all([
        api.criteria.get(normalized),
        api.criteria.history(normalized),
        api.trials.eligibility(normalized),
      ]);
      setExtraction(criteria);
      setHistory(historyResult);
      setCleaned(eligibility.cleaned_eligibility_text ?? "");
      selectStudy(normalized);
    } catch (caught) {
      setExtraction(null);
      setHistory(null);
      setError(caught instanceof Error ? caught.message : "Eligibility criteria could not be loaded.");
    } finally {
      setLoading(false);
    }
  }

  async function extract() {
    setExtracting(true);
    setError("");
    try {
      const normalized = nctId.toUpperCase();
      await api.criteria.extract(normalized);
      setSuccess("A new extraction was created and saved by the backend.");
      await load(normalized);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Extraction failed.");
    } finally {
      setExtracting(false);
    }
  }

  const criteria = extraction
    ? [...extraction.inclusion_criteria, ...extraction.exclusion_criteria, ...extraction.unknown_criteria]
    : [];

  return (
    <>
      <PageHeader title="Eligibility criteria" description="Review deterministic backend extractions without changing or clinically interpreting the original criterion text." />
      <Card>
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end">
          <label className="flex-1 text-sm font-medium text-slate-700">NCT ID<input className={`${inputClass} mt-1.5 uppercase`} value={nctId} onChange={(event) => setNctId(event.target.value)} placeholder="NCT12345678" /></label>
          <button className={buttonClass} onClick={() => void load()} disabled={loading}>Load criteria</button>
          <button className={secondaryButtonClass} onClick={() => void extract()} disabled={extracting || !nctId}><RefreshCw className="size-4" /> Extract new version</button>
        </div>
      </Card>
      {error && <div className="mt-4"><ErrorState message={error} /></div>}
      {success && <div className="mt-4"><SuccessMessage>{success}</SuccessMessage></div>}
      {loading && <LoadingState label="Loading eligibility extraction..." />}
      {!loading && extraction && (
        <>
          <div className="mt-6 grid gap-6 xl:grid-cols-2">
            <Card title="Original eligibility text" description="Unmodified upstream text.">
              <pre className="max-h-80 overflow-auto whitespace-pre-wrap font-sans text-sm leading-6 text-slate-700">{extraction.original_eligibility_text}</pre>
            </Card>
            <Card title="Cleaned eligibility text" description="Read-only backend cleaning output.">
              <pre className="max-h-80 overflow-auto whitespace-pre-wrap font-sans text-sm leading-6 text-slate-700">{cleaned || "No cleaned text returned."}</pre>
            </Card>
          </div>
          <div className="mt-6 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            {[
              ["Extraction version", extraction.extraction_version],
              ["Total criteria", extraction.summary.total_criteria],
              ["Inclusion", extraction.summary.inclusion_count],
              ["Needs review", extraction.summary.needs_review_count],
            ].map(([label, value]) => <div key={String(label)} className="rounded-xl border border-slate-200 bg-white p-4"><p className="text-xs text-slate-500">{label}</p><p className="mt-1 text-xl font-semibold">{value}</p></div>)}
          </div>
          <Card className="mt-6" title="Extracted criteria" description={`Version ${extraction.extraction_version} · ${extraction.extraction_method}`}>
            <div className="space-y-4">
              {criteria.length ? criteria.map((criterion) => <CriterionCard key={criterion.criterion_id} criterion={criterion} onUpdated={() => void load()} />) : <EmptyState title="No criteria extracted" />}
            </div>
          </Card>
          <Card className="mt-6" title="Extraction history" description="Versioned backend records for audit and review.">
            <div className="divide-y divide-slate-100">
              {history?.extractions.map((item) => <div key={item.extraction_id} className="grid gap-2 py-3 text-sm md:grid-cols-4"><strong>v{item.extraction_version}</strong><span>{item.total_criteria} criteria</span><span>{item.needs_review_count} need review</span><span className="text-slate-500">{new Date(item.extraction_timestamp).toLocaleString()}</span></div>)}
            </div>
          </Card>
        </>
      )}
    </>
  );
}
