import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import TrialDiscoveryPage from "@/app/trial-discovery/page";
import SyntheticLabPage from "@/app/synthetic-lab/page";
import MatchingPage from "@/app/matching/page";
import ReportsPage from "@/app/reports/page";
import PreScreeningPage from "@/app/pre-screening/page";
import { AppShell } from "@/components/app-shell";
import { AuthProvider } from "@/lib/auth-context";
import { Badge, EmptyState, ErrorState, LoadingState } from "@/components/ui";
import { renderWithStudy, jsonResponse } from "@/test/helpers";

vi.mock("next/navigation", () => ({
  usePathname: () => "/",
  useRouter: () => ({ replace: vi.fn() }),
}));

const testUser = {
  id: 1,
  email: "researcher@example.test",
  display_name: "Test Researcher",
  provider: "google",
  role: "RESEARCHER" as const,
  account_status: "ACTIVE" as const,
  created_at: "2026-01-01",
  updated_at: "2026-01-01",
};

const trial = {
  nct_id: "NCT12345678",
  brief_title: "Synthetic Search Trial",
  study_phase: ["PHASE2"],
  conditions: ["Diabetes"],
  interventions: [],
  locations: [{ city: "Boston", country: "United States" }],
  collaborators: [],
  raw_api_response: {},
};

const cohort = {
  cohort_id: "COH-TEST",
  scenario: "T2DM",
  profile_type: "COMPLETE",
  requested_patient_count: 1,
  generated_patient_count: 1,
  random_seed: 1,
  generator_version: "1.0",
  validation: { is_valid: true, errors: [], warnings: [], validation_version: "1.0" },
  created_at: "2026-01-01T00:00:00Z",
};

const patient = {
  patient_id: "SYN-PAT-TEST",
  cohort_id: "COH-TEST",
  profile_type: "COMPLETE",
  age: 50,
  sex_recorded: "F",
  gender_identity: "Woman",
  broad_region: "North America",
  is_synthetic: true,
  generated_at: "2026-01-01T00:00:00Z",
  generator_version: "1.0",
  generation_configuration_version: "1.0",
  random_seed: 1,
  diagnoses: [],
  laboratory_measurements: [],
  medications: [],
  anthropometrics: {},
  medical_history: {},
  field_provenance: {},
  data_completeness: "COMPLETE",
};

describe("TrialBridge application", () => {
  beforeEach(() => localStorage.clear());
  afterEach(() => vi.restoreAllMocks());

  it("renders the application navigation and safety messaging", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(jsonResponse({ status: "ok" }));
    renderWithStudy(<AuthProvider initialUser={testUser}><AppShell><div>Dashboard content</div></AppShell></AuthProvider>);

    expect(screen.getByRole("navigation", { name: "Main navigation" })).toBeInTheDocument();
    expect(screen.getByText("Synthetic Patient Lab")).toBeInTheDocument();
    expect(screen.getByText(/not a clinically validated system/i)).toBeInTheDocument();
    await waitFor(() => expect(screen.getByText("Backend connected")).toBeInTheDocument());
  });

  it("supports loading, empty, error, and criterion status states", () => {
    renderWithStudy(
      <>
        <LoadingState label="Working" />
        <EmptyState title="Nothing saved" />
        <ErrorState message="Backend unavailable" />
        <Badge value="MET" />
        <Badge value="NEEDS_REVIEW" />
      </>,
    );
    expect(screen.getByText("Working")).toBeInTheDocument();
    expect(screen.getByText("Nothing saved")).toBeInTheDocument();
    expect(screen.getByText("Backend unavailable")).toBeInTheDocument();
    expect(screen.getAllByText("NEEDS REVIEW")).toHaveLength(1);
  });

  it("searches trials and persists the selected study", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      jsonResponse({
        studies: [trial],
        next_page_token: null,
        has_next_page: false,
        filters: { returned_count: 1, received_count: 1 },
      }),
    );
    const user = userEvent.setup();
    renderWithStudy(<TrialDiscoveryPage />);
    await user.type(screen.getByLabelText("Condition"), "diabetes");
    await user.click(screen.getByRole("button", { name: "Search trials" }));
    const result = await screen.findByText("Synthetic Search Trial");
    await user.click(result.closest("button")!);
    expect(await screen.findByText(/is now the selected study/i)).toBeInTheDocument();
    expect(localStorage.getItem("trialbridge:selected-study")).toBe("NCT12345678");
  });

  it("generates a synthetic cohort through the backend", async () => {
    let generated = false;
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (init?.method === "POST" && url.includes("/cohorts/generate")) {
        generated = true;
        return jsonResponse(cohort, 201);
      }
      if (url.includes("/patients")) return jsonResponse({ items: [patient], page: 1, page_size: 20, total: 1 });
      return jsonResponse({ items: generated ? [cohort] : [], page: 1, page_size: 20, total: generated ? 1 : 0 });
    });
    const user = userEvent.setup();
    renderWithStudy(<SyntheticLabPage />);
    await screen.findByText("No cohorts yet");
    await user.click(screen.getByRole("button", { name: "Generate cohort" }));
    expect(await screen.findByText(/was generated and validated/i)).toBeInTheDocument();
    expect((await screen.findAllByText("SYN-PAT-TEST")).length).toBeGreaterThan(0);
  });

  it("displays matching classifications and criterion explanations from the API", async () => {
    localStorage.setItem("trialbridge:selected-study", "NCT12345678");
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input, init) => {
      const url = String(input);
      if (url.includes("/api/synthetic/cohorts") && !url.includes("/patients")) return jsonResponse({ items: [cohort], total: 1, page: 1, page_size: 20 });
      if (url.includes("/patients")) return jsonResponse({ items: [patient], total: 1, page: 1, page_size: 20 });
      if (url.includes("/criteria")) return jsonResponse({ nct_id: "NCT12345678", extraction_id: 1, extraction_version: 1, extraction_method: "deterministic", extraction_status: "COMPLETED", extraction_timestamp: "2026-01-01", summary: {}, inclusion_criteria: [], exclusion_criteria: [], unknown_criteria: [], original_eligibility_text: "Test" });
      if (init?.method === "POST") return jsonResponse({ matching_run_id: 9, nct_id: "NCT12345678", trial_id: 1, extraction_id: 1, extraction_version: 1, matching_engine_version: "1.0", run_timestamp: "2026-01-01", patient_count: 1, criteria_count: 1, overall_counts: { POTENTIAL_MATCH: 1, NEEDS_REVIEW: 0, NOT_MATCHED: 0 }, patient_results: [{ patient_result_id: 1, patient_id: "SYN-PAT-TEST", overall_classification: "POTENTIAL_MATCH", overall_reason: "Backend result", counts: { met: 1, not_met: 0, unknown: 0, needs_review: 0 }, evaluation_timestamp: "2026-01-01", criterion_results: [{ criterion_result_id: 1, criterion_id: 1, original_text: "Age at least 18", normalized_text: "Age >= 18", criterion_type: "INCLUSION", clinical_category: "AGE", status: "MET", patient_value: "50", criterion_threshold: "18", comparison_operator: ">=", explanation: "Saved backend explanation", review_reason: null, evaluation_method: "numeric" }] }] }, 201);
      return jsonResponse({});
    });
    const user = userEvent.setup();
    renderWithStudy(<MatchingPage />);
    await waitFor(() => expect(screen.getByRole("combobox", { name: "Synthetic cohort" })).toHaveTextContent("COH-TEST"));
    await user.selectOptions(screen.getByRole("combobox", { name: "Synthetic cohort" }), "COH-TEST");
    await user.click(screen.getByRole("button", { name: "Load inputs" }));
    await screen.findByText("Profiles selected for backend evaluation");
    await user.click(screen.getByRole("button", { name: "Run matching" }));
    expect((await screen.findAllByText("POTENTIAL MATCH")).length).toBeGreaterThan(0);
    expect(await screen.findByText("Saved backend explanation")).toBeInTheDocument();
  });

  it("renders a consolidated backend report", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(jsonResponse({
      data: {
        nct_id: "NCT12345678",
        generated_at: "2026-01-01T00:00:00Z",
        study_overview: { title: "Reported Trial", nct_id: "NCT12345678" },
        matching_outcome_distribution: { potential_matches: 1, not_matched: 0 },
        recruitment_funnel: { stages: [{ name: "profiles_assessed", count: 1 }] },
        prescreening_status: { questionnaires_completed: 0 },
        human_review_workload: { total: 1 },
        recruitment_bottlenecks: [],
        open_operational_actions: [],
        site_readiness_summary: {},
        module_6_summary: {},
        methodology_and_limitations: ["Saved synthetic records only."],
        source_references: { trial_id: 1 },
      },
    }));
    const user = userEvent.setup();
    renderWithStudy(<ReportsPage />);
    await user.type(screen.getByLabelText("NCT ID"), "NCT12345678");
    await user.click(screen.getByRole("button", { name: "Generate report" }));
    expect((await screen.findAllByText("Reported Trial")).length).toBeGreaterThan(0);
    expect(screen.getByText("Saved synthetic records only.")).toBeInTheDocument();
  });

  it("renders questionnaire categories and simulated response controls", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(async (input) => {
      const url = String(input);
      if (url.includes("/matching/runs")) return jsonResponse({
        items: [{ matching_run_id: 2, nct_id: "NCT12345678", extraction_id: 1, extraction_version: 1, matching_engine_version: "1", run_timestamp: "2026-01-01", patient_count: 1, criteria_count: 1, overall_counts: { POTENTIAL_MATCH: 1, NEEDS_REVIEW: 0, NOT_MATCHED: 0 } }],
        page: 1,
        page_size: 20,
        total: 1,
      });
      if (url.includes("/assessments")) return jsonResponse({ items: [], page: 1, page_size: 100, total: 0 });
      if (url.includes("/responses")) return jsonResponse({ items: [], page: 1, page_size: 100, total: 0 });
      if (url.includes("/questionnaires")) return jsonResponse({
        items: [{
          questionnaire_id: 5,
          nct_id: "NCT12345678",
          extraction_version: 1,
          matching_run_id: 2,
          synthetic_patient_id: "SYN-PAT-TEST",
          questionnaire_version: 1,
          generation_rules_version: "1",
          questionnaire_status: "ACTIVE",
          created_at: "2026-01-01",
          questions: [{
            question_id: 11,
            criterion_id: 3,
            criterion_type: "INCLUSION",
            category: "MEDICATION",
            display_question: "Is the fictional patient taking the configured medication?",
            response_type: "YES_NO_UNKNOWN",
            response_options: ["YES", "NO", "UNKNOWN"],
            required: true,
            manual_review_required: false,
            review_reason: null,
            questionnaire_version: 1,
            extraction_version: 1,
          }],
        }],
        page: 1,
        page_size: 100,
        total: 1,
      });
      return jsonResponse({});
    });
    const user = userEvent.setup();
    renderWithStudy(<PreScreeningPage />);
    await user.type(screen.getByLabelText("NCT ID"), "NCT12345678");
    await user.click(screen.getByRole("button", { name: "Load records" }));
    expect(await screen.findByText("MEDICATION")).toBeInTheDocument();
    expect(screen.getByText(/fictional patient taking/i)).toBeInTheDocument();
    expect(screen.getByRole("option", { name: "YES" })).toBeInTheDocument();
  });
});
