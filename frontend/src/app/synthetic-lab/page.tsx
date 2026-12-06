"use client";

import { CheckCircle2, FlaskConical, RefreshCw } from "lucide-react";
import { useCallback, useEffect, useState } from "react";
import { api } from "@/lib/api-client";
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
import type { Cohort, Page, Patient, ProfileType, Scenario } from "@/lib/types";

const scenarios: Scenario[] = ["T2DM", "CKD", "HYPERTENSION", "GENERAL_COHORT"];
const profileTypes: ProfileType[] = ["BASIC", "COMPLETE", "INCOMPLETE", "MULTIPLE_COMORBIDITY", "BOUNDARY_VALUE", "COMPLEX"];

export default function SyntheticLabPage() {
  const [scenario, setScenario] = useState<Scenario>("T2DM");
  const [profileType, setProfileType] = useState<ProfileType>("COMPLETE");
  const [patientCount, setPatientCount] = useState(10);
  const [cohorts, setCohorts] = useState<Page<Cohort> | null>(null);
  const [selected, setSelected] = useState<Cohort | null>(null);
  const [patients, setPatients] = useState<Patient[]>([]);
  const [activePatient, setActivePatient] = useState<Patient | null>(null);
  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState("");
  const [success, setSuccess] = useState("");

  const loadCohorts = useCallback(async () => {
    setLoading(true);
    try {
      const response = await api.synthetic.list();
      setCohorts(response);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Cohort loading failed.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    queueMicrotask(() => {
      void loadCohorts();
    });
  }, [loadCohorts]);

  async function generate() {
    setGenerating(true);
    setError("");
    setSuccess("");
    try {
      const created = await api.synthetic.generate({
        scenario,
        profile_type: profileType,
        patient_count: patientCount,
        include_missing_values: profileType === "INCOMPLETE",
      });
      setSuccess(`Cohort ${created.cohort_id} was generated and validated by the backend.`);
      await loadCohorts();
      await selectCohort(created);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Cohort generation failed.");
    } finally {
      setGenerating(false);
    }
  }

  async function selectCohort(cohort: Cohort) {
    setSelected(cohort);
    setActivePatient(null);
    setLoading(true);
    setError("");
    try {
      const response = await api.synthetic.patients(cohort.cohort_id);
      setPatients(response.items);
      setActivePatient(response.items[0] ?? null);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Patient profiles could not be loaded.");
    } finally {
      setLoading(false);
    }
  }

  async function validate() {
    if (!selected) return;
    setError("");
    try {
      const result = await api.synthetic.validate(selected.cohort_id);
      const validation = result.validation as { is_valid?: boolean } | undefined;
      setSuccess(validation?.is_valid ? "Backend validation passed." : "Backend validation completed with findings; review the cohort details.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Validation failed.");
    }
  }

  return (
    <>
      <PageHeader title="Synthetic patient lab" description="Generate and inspect fictional patient profiles for software testing. This workspace never accepts real patient information." />
      <div className="mb-6 flex items-start gap-3 rounded-xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-900">
        <FlaskConical className="mt-0.5 size-5 shrink-0" />
        <p><strong>SYNTHETIC DATA — NOT REAL PATIENT RECORDS.</strong> Do not enter patient names, contact information, EHR data, or any real patient details.</p>
      </div>
      <Card title="Generate a cohort" description="Scenario, profile type, and cohort size are validated by Module 3.">
        <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-4">
          <label className="text-sm font-medium text-slate-700">Scenario<select className={`${inputClass} mt-1.5`} value={scenario} onChange={(event) => setScenario(event.target.value as Scenario)}>{scenarios.map((item) => <option key={item}>{item}</option>)}</select></label>
          <label className="text-sm font-medium text-slate-700">Profile type<select className={`${inputClass} mt-1.5`} value={profileType} onChange={(event) => setProfileType(event.target.value as ProfileType)}>{profileTypes.map((item) => <option key={item}>{item}</option>)}</select></label>
          <label className="text-sm font-medium text-slate-700">Cohort size<input className={`${inputClass} mt-1.5`} type="number" min={1} max={500} value={patientCount} onChange={(event) => setPatientCount(Number(event.target.value))} /></label>
          <button className={`${buttonClass} self-end`} onClick={() => void generate()} disabled={generating || patientCount < 1 || patientCount > 500}><FlaskConical className="size-4" /> Generate cohort</button>
        </div>
      </Card>
      {error && <div className="mt-4"><ErrorState message={error} /></div>}
      {success && <div className="mt-4"><SuccessMessage>{success}</SuccessMessage></div>}
      {loading && <LoadingState label="Loading synthetic cohort data..." />}
      {!loading && (
        <div className="mt-6 grid gap-6 xl:grid-cols-[.55fr_1.45fr]">
          <Card title="Stored cohorts" description={`${cohorts?.total ?? 0} records`}>
            <div className="max-h-[640px] space-y-2 overflow-y-auto">
              {cohorts?.items.length ? cohorts.items.map((cohort) => (
                <button key={cohort.cohort_id} onClick={() => void selectCohort(cohort)} className={`w-full rounded-lg border p-3 text-left ${selected?.cohort_id === cohort.cohort_id ? "border-teal-500 bg-teal-50" : "border-slate-200 hover:bg-slate-50"}`}>
                  <p className="font-mono text-xs font-semibold text-teal-800">{cohort.cohort_id}</p>
                  <p className="mt-2 font-medium">{cohort.scenario} · {cohort.profile_type}</p>
                  <p className="mt-1 text-xs text-slate-500">{cohort.generated_patient_count} profiles · {cohort.validation.is_valid ? "Valid" : "Review validation"}</p>
                </button>
              )) : <EmptyState title="No cohorts yet" />}
            </div>
          </Card>
          <div className="space-y-6">
            {!selected ? <Card><EmptyState title="Select a cohort" description="Choose a stored cohort to inspect its generated profiles." /></Card> : (
              <>
                <Card title="Cohort details" description={selected.cohort_id} action={<button className={secondaryButtonClass} onClick={() => void validate()}><RefreshCw className="size-4" /> Validate</button>}>
                  <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
                    {[["Scenario", selected.scenario], ["Profile type", selected.profile_type], ["Profiles", selected.generated_patient_count], ["Generator", selected.generator_version]].map(([label, value]) => <div key={label}><p className="text-xs text-slate-500">{label}</p><p className="mt-1 font-semibold">{value}</p></div>)}
                  </div>
                  <div className="mt-4 flex items-start gap-2 rounded-lg bg-slate-50 p-3 text-sm">
                    <CheckCircle2 className={`mt-0.5 size-4 ${selected.validation.is_valid ? "text-emerald-600" : "text-amber-600"}`} />
                    <div><p>{selected.validation.is_valid ? "Validation passed" : "Validation requires review"}</p><p className="text-xs text-slate-500">{selected.validation.warnings.join(" ") || "No validation warnings."}</p></div>
                  </div>
                </Card>
                <div className="grid gap-6 lg:grid-cols-[.7fr_1.3fr]">
                  <Card title="Synthetic profiles" description={`${patients.length} profiles on this page`}>
                    <div className="max-h-96 space-y-2 overflow-y-auto">
                      {patients.map((patient) => <button key={patient.patient_id} onClick={() => setActivePatient(patient)} className={`w-full rounded-lg border p-3 text-left ${activePatient?.patient_id === patient.patient_id ? "border-teal-500 bg-teal-50" : "border-slate-200"}`}><p className="font-mono text-xs text-teal-800">{patient.patient_id}</p><p className="mt-1 text-sm">Age {patient.age} · {patient.data_completeness}</p></button>)}
                    </div>
                  </Card>
                  <Card title={activePatient?.patient_id ?? "Profile details"} description="Fictional generated profile">
                    {!activePatient ? <EmptyState title="Select a profile" /> : (
                      <div className="space-y-5 text-sm">
                        <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">{[["Age", activePatient.age], ["Sex recorded", activePatient.sex_recorded], ["Gender identity", activePatient.gender_identity], ["Region", activePatient.broad_region]].map(([label, value]) => <div key={label}><p className="text-xs text-slate-500">{label}</p><p className="mt-1 font-medium">{String(value ?? "Unknown")}</p></div>)}</div>
                        {[
                          ["Diagnoses", activePatient.diagnoses],
                          ["Laboratory measurements", activePatient.laboratory_measurements],
                          ["Medications", activePatient.medications],
                        ].map(([label, rows]) => <div key={label as string}><p className="mb-2 font-semibold">{label as string}</p><div className="space-y-2">{(rows as Array<Record<string, unknown>>).map((row, index) => <div key={index} className="rounded-lg bg-slate-50 p-3">{Object.entries(row).filter(([key]) => key !== "provenance").slice(0, 5).map(([key, value]) => <p key={key}><span className="text-slate-500">{key.replaceAll("_", " ")}:</span> {typeof value === "object" ? JSON.stringify(value) : String(value)}</p>)}</div>)}</div></div>)}
                        <div className="flex flex-wrap gap-2"><Badge value="SYNTHETIC" /><Badge value={activePatient.data_completeness} /></div>
                      </div>
                    )}
                  </Card>
                </div>
              </>
            )}
          </div>
        </div>
      )}
    </>
  );
}
