import type {
  Assessment,
  AuditLog,
  AuthSession,
  AuthUser,
  Cohort,
  CriteriaExtraction,
  ExtractionHistory,
  JsonRecord,
  MatchingRun,
  MatchingRunListItem,
  OperationsData,
  Page,
  Patient,
  PrescreeningResponse,
  ProfileType,
  Questionnaire,
  Scenario,
  Trial,
  TrialSearchResponse,
} from "@/lib/types";

export class ApiError extends Error {
  constructor(
    message: string,
    public readonly status: number,
    public readonly code?: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export const apiBaseUrl =
  process.env.NEXT_PUBLIC_API_BASE_URL?.replace(/\/$/, "") || "/backend-api";

function queryString(params: Record<string, string | number | boolean | undefined>) {
  const search = new URLSearchParams();
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== "") search.set(key, String(value));
  });
  const value = search.toString();
  return value ? `?${value}` : "";
}

export async function apiRequest<T>(
  path: string,
  init: RequestInit = {},
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${apiBaseUrl}${path}`, {
      ...init,
      headers: {
        Accept: "application/json",
        ...(init.body ? { "Content-Type": "application/json" } : {}),
        ...init.headers,
      },
      cache: "no-store",
      credentials: "same-origin",
    });
  } catch {
    throw new ApiError(
      "Cannot reach the TrialBridge backend. Check the API URL and ensure FastAPI is running.",
      0,
      "network_error",
    );
  }

  if (response.status === 204) return undefined as T;
  const payload = await response.json().catch(() => null);
  if (!response.ok) {
    const detail = payload?.detail;
    const message =
      typeof detail === "string"
        ? detail
        : detail?.message || payload?.message || "The backend request failed.";
    throw new ApiError(message, response.status, detail?.code);
  }
  return payload as T;
}

const get = <T>(path: string) => apiRequest<T>(path);
const post = <T>(path: string, body: unknown = {}) =>
  apiRequest<T>(path, { method: "POST", body: JSON.stringify(body) });
const patch = <T>(path: string, body: unknown) =>
  apiRequest<T>(path, { method: "PATCH", body: JSON.stringify(body) });
const del = <T>(path: string) =>
  apiRequest<T>(path, { method: "DELETE" });

export const api = {
  auth: {
    me: () => get<AuthUser>("/api/auth/me"),
    logout: () => post<void>("/api/auth/logout"),
    logoutAll: () => post<void>("/api/auth/logout-all"),
    sessions: () => get<AuthSession[]>("/api/auth/sessions"),
    revokeSession: (id: number) => del<void>(`/api/auth/sessions/${id}`),
    users: () => get<AuthUser[]>("/api/users"),
    updateRole: (id: number, role: AuthUser["role"]) =>
      patch<AuthUser>(`/api/users/${id}/role`, { role }),
    updateStatus: (id: number, account_status: AuthUser["account_status"]) =>
      patch<AuthUser>(`/api/users/${id}/status`, { account_status }),
    auditLogs: (page = 1) =>
      get<Page<AuditLog>>(`/api/audit-logs?page=${page}&page_size=50`),
  },
  health: () => get<{ status: string }>("/api/trials/health"),
  trials: {
    search: (params: {
      condition?: string;
      intervention?: string;
      page_token?: string;
    }) =>
      get<TrialSearchResponse>(
        `/api/trials/search${queryString({
          ...params,
          page_size: 20,
          freshness_filter: false,
          exclude_unknown: false,
        })}`,
      ),
    get: (nctId: string) => get<Trial>(`/api/trials/${nctId}`),
    eligibility: (nctId: string) =>
      get<{
        original_eligibility_text?: string | null;
        cleaned_eligibility_text?: string | null;
      }>(`/api/trials/${nctId}/eligibility`),
  },
  criteria: {
    extract: (nctId: string) =>
      post<CriteriaExtraction>(`/api/trials/${nctId}/extract-criteria`),
    get: (nctId: string) =>
      get<CriteriaExtraction>(`/api/trials/${nctId}/criteria`),
    history: (nctId: string) =>
      get<ExtractionHistory>(`/api/trials/${nctId}/criteria/history`),
    review: (
      criterionId: number,
      body: { review_status: string; reviewer_note?: string },
    ) => patch<unknown>(`/api/criteria/${criterionId}/review`, body),
  },
  synthetic: {
    list: (page = 1) =>
      get<Page<Cohort>>(
        `/api/synthetic/cohorts${queryString({ page, page_size: 20 })}`,
      ),
    generate: (body: {
      scenario: Scenario;
      profile_type: ProfileType;
      patient_count: number;
      include_missing_values: boolean;
    }) => post<Cohort>("/api/synthetic/cohorts/generate", body),
    get: (cohortId: string) =>
      get<Cohort>(`/api/synthetic/cohorts/${cohortId}`),
    patients: (cohortId: string, page = 1) =>
      get<Page<Patient>>(
        `/api/synthetic/cohorts/${cohortId}/patients${queryString({
          page,
          page_size: 20,
        })}`,
      ),
    validate: (cohortId: string) =>
      post<JsonRecord>(`/api/synthetic/cohorts/${cohortId}/validate`),
  },
  matching: {
    list: (nctId?: string) =>
      get<Page<MatchingRunListItem>>(
        `/api/matching/runs${queryString({ nct_id: nctId, page_size: 20 })}`,
      ),
    run: (body: {
      nct_id: string;
      extraction_version: number;
      patient_ids: string[];
    }) => post<MatchingRun>("/api/matching/run", body),
    get: (runId: number) =>
      get<MatchingRun>(`/api/matching/runs/${runId}`),
    summary: (nctId: string) =>
      get<JsonRecord>(`/api/matching/trials/${nctId}/summary`),
  },
  prescreening: {
    list: (nctId: string, patientId?: string) =>
      get<Page<Questionnaire>>(
        `/api/prescreening/questionnaires${queryString({
          nct_id: nctId,
          synthetic_patient_id: patientId,
          page_size: 100,
        })}`,
      ),
    generate: (body: JsonRecord) =>
      post<Questionnaire>("/api/prescreening/questionnaires/generate", body),
    responses: (questionnaireId: number) =>
      get<Page<PrescreeningResponse>>(
        `/api/prescreening/questionnaires/${questionnaireId}/responses?page_size=100`,
      ),
    respond: (questionnaireId: number, body: JsonRecord) =>
      post<PrescreeningResponse>(
        `/api/prescreening/questionnaires/${questionnaireId}/responses`,
        body,
      ),
    updateResponse: (responseId: number, body: JsonRecord) =>
      patch<PrescreeningResponse>(
        `/api/prescreening/responses/${responseId}`,
        body,
      ),
    assess: (questionnaireId: number) =>
      post<Assessment>(
        `/api/prescreening/questionnaires/${questionnaireId}/assess`,
      ),
    assessments: (nctId: string) =>
      get<Page<Assessment>>(
        `/api/prescreening/assessments${queryString({
          nct_id: nctId,
          page_size: 100,
        })}`,
      ),
    notes: (assessmentId: number) =>
      get<JsonRecord[]>(`/api/prescreening/assessments/${assessmentId}/notes`),
  },
  recruitment: {
    dashboard: () => get<JsonRecord>("/api/recruitment/dashboard"),
    records: (nctId?: string) =>
      get<Page<JsonRecord>>(
        `/api/recruitment/records${queryString({ nct_id: nctId, page_size: 100 })}`,
      ),
    create: (body: JsonRecord) =>
      post<JsonRecord>("/api/recruitment/records", body),
    updateStatus: (id: number, body: JsonRecord) =>
      patch<JsonRecord>(`/api/recruitment/records/${id}/status`, body),
  },
  operations: {
    workspace: (nctId: string) =>
      get<OperationsData>(`/api/recruitment-operations/studies/${nctId}/workspace`),
    funnel: (nctId: string) =>
      get<OperationsData>(`/api/recruitment-operations/studies/${nctId}/funnel`),
    analyzeBottlenecks: (nctId: string) =>
      post<OperationsData>(
        `/api/recruitment-operations/studies/${nctId}/bottlenecks/analyze`,
      ),
    bottlenecks: (nctId: string) =>
      get<Page<JsonRecord>>(
        `/api/recruitment-operations/studies/${nctId}/bottlenecks?page_size=20`,
      ),
    queue: (nctId: string) =>
      get<Page<JsonRecord>>(
        `/api/recruitment-operations/review-queue${queryString({
          nct_id: nctId,
          page_size: 100,
        })}`,
      ),
    updateQueueStatus: (id: number, body: JsonRecord) =>
      patch<OperationsData>(
        `/api/recruitment-operations/review-queue/${id}/status`,
        body,
      ),
    actions: (nctId: string) =>
      get<Page<JsonRecord>>(
        `/api/recruitment-operations/actions${queryString({
          nct_id: nctId,
          page_size: 100,
        })}`,
      ),
    createAction: (body: JsonRecord) =>
      post<OperationsData>("/api/recruitment-operations/actions", body),
    updateActionStatus: (id: number, body: JsonRecord) =>
      patch<OperationsData>(
        `/api/recruitment-operations/actions/${id}/status`,
        body,
      ),
    report: (nctId: string) =>
      get<OperationsData>(
        `/api/recruitment-operations/studies/${nctId}/report`,
      ),
    snapshots: (nctId: string) =>
      get<Page<JsonRecord>>(
        `/api/recruitment-operations/studies/${nctId}/snapshots?page_size=100`,
      ),
    createSnapshot: (nctId: string, label?: string) =>
      post<OperationsData>(
        `/api/recruitment-operations/studies/${nctId}/snapshots`,
        { label },
      ),
    compareSnapshots: (previous: number, current: number) =>
      post<OperationsData>("/api/recruitment-operations/snapshots/compare", {
        previous_snapshot_id: previous,
        current_snapshot_id: current,
      }),
  },
  intelligence: {
    dashboard: (nctId: string) =>
      get<JsonRecord>(`/api/study-intelligence/dashboard/${nctId}`),
    analyzeDiversity: (body: JsonRecord) =>
      post<OperationsData>("/api/study-intelligence/diversity/analyze", body),
    analyzeFeasibility: (body: JsonRecord) =>
      post<OperationsData>("/api/study-intelligence/feasibility/analyze", body),
    analyzeProtocol: (body: JsonRecord) =>
      post<OperationsData>("/api/study-intelligence/protocol/analyze", body),
    sites: (nctId: string) =>
      get<Page<JsonRecord>>(
        `/api/study-intelligence/sites/profiles${queryString({
          nct_id: nctId,
          page_size: 100,
        })}`,
      ),
    compareSites: (nctId: string) =>
      get<{ items: JsonRecord[] }>(
        `/api/study-intelligence/sites/trials/${nctId}/compare`,
      ),
    insights: (nctId: string) =>
      get<Page<JsonRecord>>(
        `/api/study-intelligence/trials/${nctId}/insights?page_size=100`,
      ),
    generateInsights: (nctId: string) =>
      post<{ items: JsonRecord[] }>(
        `/api/study-intelligence/trials/${nctId}/generate-insights`,
      ),
  },
};
