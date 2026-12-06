"use client";

import { Check, ExternalLink, Search } from "lucide-react";
import { useState, type FormEvent } from "react";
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
import type { Trial, TrialSearchResponse } from "@/lib/types";

export default function TrialDiscoveryPage() {
  const [condition, setCondition] = useState("");
  const [intervention, setIntervention] = useState("");
  const [result, setResult] = useState<TrialSearchResponse | null>(null);
  const [selected, setSelected] = useState<Trial | null>(null);
  const [tokens, setTokens] = useState<(string | undefined)[]>([undefined]);
  const [pageIndex, setPageIndex] = useState(0);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");
  const { selectedNctId, selectStudy } = useStudy();

  async function search(token?: string, newSearch = false) {
    if (!condition.trim() && !intervention.trim()) {
      setError("Enter a condition, an intervention, or both.");
      return;
    }
    setLoading(true);
    setError("");
    setSuccess("");
    try {
      const response = await api.trials.search({
        condition: condition.trim() || undefined,
        intervention: intervention.trim() || undefined,
        page_token: token,
      });
      setResult(response);
      if (newSearch) {
        setTokens([undefined, response.next_page_token ?? undefined]);
        setPageIndex(0);
      } else if (response.next_page_token && !tokens.includes(response.next_page_token)) {
        setTokens((current) => [...current.slice(0, pageIndex + 1), response.next_page_token!]);
      }
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Trial search failed.");
    } finally {
      setLoading(false);
    }
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    void search(undefined, true);
  }

  function chooseTrial(trial: Trial) {
    setSelected(trial);
    selectStudy(trial.nct_id);
    setSuccess(`${trial.nct_id} is now the selected study for other pages.`);
  }

  return (
    <>
      <PageHeader
        title="Trial discovery"
        description="Search public ClinicalTrials.gov records through the TrialBridge backend. Records are persisted by the API and can be selected for the rest of the workflow."
      />
      <Card>
        <form onSubmit={submit} className="grid gap-4 md:grid-cols-2 xl:grid-cols-[1fr_1fr_auto]">
          <label className="text-sm font-medium text-slate-700">
            Condition
            <input className={`${inputClass} mt-1.5`} value={condition} onChange={(event) => setCondition(event.target.value)} placeholder="e.g. Type 2 diabetes" />
          </label>
          <label className="text-sm font-medium text-slate-700">
            Intervention
            <input className={`${inputClass} mt-1.5`} value={intervention} onChange={(event) => setIntervention(event.target.value)} placeholder="e.g. metformin" />
          </label>
          <button type="submit" className={`${buttonClass} self-end`} disabled={loading}>
            <Search className="size-4" /> Search trials
          </button>
        </form>
        <div className="mt-4 text-xs text-slate-500">
          Freshness and unknown-status filtering are disabled for this broad research search; values returned by ClinicalTrials.gov remain unchanged.
        </div>
      </Card>
      {error && <div className="mt-4"><ErrorState message={error} /></div>}
      {success && <div className="mt-4"><SuccessMessage>{success}</SuccessMessage></div>}
      {loading && <LoadingState label="Searching ClinicalTrials.gov through the backend..." />}
      {!loading && result && (
        <div className="mt-6 grid gap-6 xl:grid-cols-[1.35fr_.65fr]">
          <Card title={`${result.studies.length} trials on this page`} description={`Returned ${result.filters["returned_count"] as number} of ${result.filters["received_count"] as number} upstream studies.`}>
            {result.studies.length === 0 ? (
              <EmptyState title="No trials returned" description="Adjust the search terms or check the backend integration." />
            ) : (
              <div className="space-y-3">
                {result.studies.map((trial) => (
                  <button
                    key={trial.nct_id}
                    onClick={() => chooseTrial(trial)}
                    className={`w-full rounded-lg border p-4 text-left transition ${
                      selectedNctId === trial.nct_id ? "border-teal-500 bg-teal-50" : "border-slate-200 hover:border-slate-300 hover:bg-slate-50"
                    }`}
                  >
                    <div className="flex flex-wrap items-start justify-between gap-3">
                      <div>
                        <p className="text-xs font-semibold tracking-wide text-teal-700">{trial.nct_id}</p>
                        <p className="mt-1 font-semibold text-slate-900">{trial.brief_title || trial.official_title || "Untitled study"}</p>
                      </div>
                      <div className="flex gap-2">
                        {trial.recruitment_status && <Badge value={trial.recruitment_status} />}
                        {selectedNctId === trial.nct_id && <Check className="size-5 text-teal-700" />}
                      </div>
                    </div>
                    <div className="mt-3 flex flex-wrap gap-x-5 gap-y-1 text-xs text-slate-500">
                      <span>{trial.study_type || "Type unavailable"}</span>
                      <span>{trial.study_phase.join(", ") || "Phase unavailable"}</span>
                      <span>{trial.lead_sponsor?.name || "Sponsor unavailable"}</span>
                      <span>{trial.locations.length} locations</span>
                    </div>
                  </button>
                ))}
                <div className="flex items-center justify-between border-t border-slate-100 pt-4">
                  <button
                    className={secondaryButtonClass}
                    disabled={pageIndex === 0 || loading}
                    onClick={() => {
                      const index = pageIndex - 1;
                      setPageIndex(index);
                      void search(tokens[index]);
                    }}
                  >
                    Previous
                  </button>
                  <span className="text-sm text-slate-500">Page {pageIndex + 1}</span>
                  <button
                    className={secondaryButtonClass}
                    disabled={!result.has_next_page || !tokens[pageIndex + 1] || loading}
                    onClick={() => {
                      const index = pageIndex + 1;
                      setPageIndex(index);
                      void search(tokens[index]);
                    }}
                  >
                    Next
                  </button>
                </div>
              </div>
            )}
          </Card>
          <Card title="Study details" description={selected ? selected.nct_id : "Select a result to inspect it."}>
            {!selected ? (
              <EmptyState title="No study selected" description="Choose a trial from the search results." />
            ) : (
              <dl className="space-y-4 text-sm">
                {[
                  ["Title", selected.official_title || selected.brief_title],
                  ["Status", selected.recruitment_status],
                  ["Type", selected.study_type],
                  ["Phase", selected.study_phase.join(", ")],
                  ["Sponsor", selected.lead_sponsor?.name],
                  ["Updated", selected.last_update?.date],
                  ["Conditions", selected.conditions.join(", ")],
                  ["Interventions", selected.interventions.map((item) => item.name).filter(Boolean).join(", ")],
                  ["Locations", selected.locations.map((item) => [item.facility, item.city, item.country].filter(Boolean).join(", ")).join("; ")],
                ].map(([label, value]) => (
                  <div key={label as string}>
                    <dt className="font-medium text-slate-500">{label}</dt>
                    <dd className="mt-1 leading-6 text-slate-900">{value || "Unavailable"}</dd>
                  </div>
                ))}
                <a className={`${secondaryButtonClass} w-full`} href={`https://clinicaltrials.gov/study/${selected.nct_id}`} target="_blank" rel="noreferrer">
                  View on ClinicalTrials.gov <ExternalLink className="size-4" />
                </a>
              </dl>
            )}
          </Card>
        </div>
      )}
    </>
  );
}
