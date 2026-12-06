export type JsonRecord = Record<string, unknown>;

export type UserRole = "ADMIN" | "RESEARCHER" | "REVIEWER" | "VIEWER";
export type AccountStatus =
  | "PENDING"
  | "ACTIVE"
  | "SUSPENDED"
  | "DEACTIVATED";

export interface AuthUser {
  id: number;
  email: string;
  display_name: string;
  picture_url?: string | null;
  provider: string;
  role: UserRole;
  account_status: AccountStatus;
  created_at: string;
  updated_at: string;
  last_login_at?: string | null;
}

export interface AuthSession {
  id: number;
  created_at: string;
  expires_at: string;
  last_activity_at: string;
  revoked_at?: string | null;
  current: boolean;
}

export interface AuditLog {
  id: number;
  actor?: {
    id: number;
    email: string;
    display_name: string;
  } | null;
  action: string;
  resource_type?: string | null;
  resource_id?: string | null;
  outcome: string;
  timestamp: string;
  correlation_id?: string | null;
  safe_metadata: JsonRecord;
}

export interface Trial {
  nct_id: string;
  brief_title?: string | null;
  official_title?: string | null;
  brief_summary?: string | null;
  study_type?: string | null;
  study_phase: string[];
  recruitment_status?: string | null;
  study_design?: JsonRecord | null;
  start_date?: { date?: string | null } | null;
  completion_date?: { date?: string | null } | null;
  last_update?: { date?: string | null } | null;
  eligibility_text?: string | null;
  cleaned_eligibility_text?: string | null;
  conditions: string[];
  interventions: Array<{ type?: string; name?: string; description?: string }>;
  locations: Array<{
    facility?: string;
    city?: string;
    state?: string;
    country?: string;
    zip?: string;
  }>;
  lead_sponsor?: { name?: string; class?: string } | null;
  collaborators: Array<{ name?: string; class?: string }>;
  raw_api_response: JsonRecord;
}

export interface TrialSearchResponse {
  studies: Trial[];
  next_page_token?: string | null;
  has_next_page: boolean;
  filters: JsonRecord;
}

export type CriterionReviewStatus =
  | "AUTO_EXTRACTED"
  | "NEEDS_REVIEW"
  | "REJECTED";

export interface Criterion {
  criterion_id: number;
  nct_id: string;
  extraction_id: number;
  extraction_version: number;
  criterion_type: "INCLUSION" | "EXCLUSION" | "UNKNOWN";
  category: string;
  original_text: string;
  normalized_text: string;
  extracted_value?: number | null;
  operator?: string | null;
  unit?: string | null;
  lower_bound?: number | null;
  upper_bound?: number | null;
  clinical_concept?: string | null;
  logical_relationship: "AND" | "OR" | "NOT" | "UNKNOWN";
  confidence: number;
  review_status: CriterionReviewStatus;
  review_reason?: string | null;
  reviewer_note?: string | null;
  extraction_method: string;
  created_at: string;
}

export interface CriteriaExtraction {
  nct_id: string;
  extraction_id: number;
  extraction_version: number;
  extraction_method: string;
  extraction_status: string;
  extraction_timestamp: string;
  summary: {
    total_criteria: number;
    inclusion_count: number;
    exclusion_count: number;
    needs_review_count: number;
  };
  inclusion_criteria: Criterion[];
  exclusion_criteria: Criterion[];
  unknown_criteria: Criterion[];
  original_eligibility_text: string;
}

export interface ExtractionHistory {
  nct_id: string;
  extractions: Array<{
    extraction_id: number;
    extraction_version: number;
    extraction_method: string;
    extraction_status: string;
    extraction_timestamp: string;
    inclusion_count: number;
    exclusion_count: number;
    needs_review_count: number;
    total_criteria: number;
  }>;
}

export type Scenario = "T2DM" | "CKD" | "HYPERTENSION" | "GENERAL_COHORT";
export type ProfileType =
  | "BASIC"
  | "COMPLETE"
  | "INCOMPLETE"
  | "MULTIPLE_COMORBIDITY"
  | "BOUNDARY_VALUE"
  | "COMPLEX";

export interface ValidationResult {
  is_valid: boolean;
  errors: string[];
  warnings: string[];
  validation_version: string;
}

export interface Cohort {
  cohort_id: string;
  scenario: Scenario;
  profile_type: ProfileType;
  requested_patient_count: number;
  generated_patient_count: number;
  random_seed: number;
  generator_version: string;
  validation: ValidationResult;
  created_at: string;
  generation_configuration?: JsonRecord;
}

export interface Patient {
  patient_id: string;
  cohort_id: string;
  profile_type: ProfileType;
  age: number;
  sex_recorded?: string | null;
  gender_identity?: string | null;
  broad_region?: string | null;
  is_synthetic: true;
  generated_at: string;
  generator_version: string;
  generation_configuration_version: string;
  random_seed: number;
  diagnoses: Array<JsonRecord>;
  laboratory_measurements: Array<JsonRecord>;
  medications: Array<JsonRecord>;
  anthropometrics: JsonRecord;
  medical_history: JsonRecord;
  data_completeness: "BASIC" | "COMPLETE" | "INCOMPLETE";
}

export interface Page<T> {
  items: T[];
  page: number;
  page_size: number;
  total: number;
}

export type MatchingClassification =
  | "POTENTIAL_MATCH"
  | "NEEDS_REVIEW"
  | "NOT_MATCHED";
export type CriterionStatus = "MET" | "NOT_MET" | "UNKNOWN" | "NEEDS_REVIEW";

export interface CriterionMatch {
  criterion_result_id: number;
  criterion_id: number;
  original_text: string;
  normalized_text: string;
  criterion_type: string;
  clinical_category: string;
  status: CriterionStatus;
  patient_value?: string | null;
  patient_unit?: string | null;
  criterion_threshold?: string | null;
  comparison_operator?: string | null;
  explanation: string;
  review_reason?: string | null;
  evaluation_method: string;
}

export interface PatientMatch {
  patient_result_id: number;
  patient_id: string;
  overall_classification: MatchingClassification;
  overall_reason: string;
  counts: {
    met: number;
    not_met: number;
    unknown: number;
    needs_review: number;
  };
  evaluation_timestamp: string;
  criterion_results: CriterionMatch[];
}

export interface MatchingRun {
  matching_run_id: number;
  nct_id: string;
  extraction_id: number;
  extraction_version: number;
  matching_engine_version: string;
  run_timestamp: string;
  patient_count: number;
  criteria_count: number;
  overall_counts: Record<MatchingClassification, number>;
  patient_results: PatientMatch[];
}

export type MatchingRunListItem = Omit<MatchingRun, "patient_results">;

export interface Question {
  question_id: number;
  criterion_id: number;
  criterion_type: string;
  category: string;
  display_question: string;
  response_type:
    | "YES_NO_UNKNOWN"
    | "NUMERIC"
    | "SINGLE_SELECT"
    | "MULTI_SELECT"
    | "TEXT"
    | "DATE"
    | "NOT_APPLICABLE";
  response_options?: string[] | null;
  required: boolean;
  manual_review_required: boolean;
  review_reason?: string | null;
  questionnaire_version: number;
  extraction_version: number;
}

export interface Questionnaire {
  questionnaire_id: number;
  nct_id: string;
  extraction_version: number;
  matching_run_id: number;
  synthetic_patient_id: string;
  questionnaire_version: number;
  generation_rules_version: string;
  questionnaire_status: "ACTIVE" | "ARCHIVED";
  created_at: string;
  questions: Question[];
}

export interface PrescreeningResponse {
  response_id: number;
  questionnaire_id: number;
  question_id: number;
  synthetic_patient_id: string;
  response_value: unknown;
  response_status:
    | "ANSWERED"
    | "UNKNOWN"
    | "NOT_ANSWERED"
    | "NOT_APPLICABLE"
    | "NEEDS_CLARIFICATION";
  reviewer_note?: string | null;
  response_version: number;
  created_at: string;
  updated_at: string;
}

export interface Assessment {
  assessment_id: number;
  questionnaire_id: number;
  questionnaire_version: number;
  matching_run_id: number;
  extraction_version: number;
  assessment_version: number;
  assessed_at: string;
  results: AssessmentResult[];
}

export interface AssessmentResult extends JsonRecord {
  result_id: number;
  question_id: number;
  original_criterion_text: string;
  submitted_response: unknown;
  submitted_response_status?: string | null;
  matching_status: CriterionStatus;
  assessment_status: string;
  explanation: string;
  review_required: boolean;
  reviewer_note?: string | null;
}

export interface OperationsData<T = JsonRecord> {
  data: T;
  disclaimer?: string;
}

export type OperationsList<T = JsonRecord> = Page<T>;
