export type OrchestratorSubfunction = {
  subfunction_id: string;
  area_id: string;
  name: string;
  description: string;
  dependencies: string[];
  required_permissions: string[];
  status: string;
  implementation_ref: string | null;
  test_ref: string | null;
  version: number;
  updated_by: string | null;
  updated_at: string;
};

export type OrchestratorSubfunctionSummary = {
  total: number;
  areas: number;
  by_status: Record<string, number>;
};

export type AccountUser = {
  user_id: string;
  email: string;
  display_name: string;
  email_verified: boolean;
  created_at?: string;
};

export type EntitlementCatalogue = {
  tier: string;
  free_core: { status: string; permanent: boolean; expires: boolean; features: string[] };
  premium: { status: string; requires_trusted_grant: boolean; features: Array<{ feature_id: string; title: string; description: string; grant_enabled: boolean; implementation_status: string }>; notice: string };
  billing_required_for_free: boolean;
  remote_license_validation: boolean;
  automatic_paid_fallback: boolean;
};

export type PicoMetric = {
  metric_id: string;
  observation_count: number;
  first_observed_at: string;
  last_observed_at: string;
  source_count: number;
};

export type PicoObservation = {
  metric_id: string;
  source: string;
  value: number;
  observed_at: string;
};

export type PicoSummary = {
  metric_id: string;
  source: string;
  sample_count: number;
  first_value: number;
  latest_value: number;
  minimum: number;
  maximum: number;
  mean: number;
  median: number;
  population_stddev: number;
  direction: "increasing" | "decreasing" | "flat";
  absolute_change: number;
  percent_change: number | null;
  explanation: string;
  observation_count: number;
};

export type Task = {
  task_id: string;
  prompt: string;
  provider: string;
  model: string;
  status: "queued" | "running" | "succeeded" | "failed" | string;
  result?: string | null;
  error?: string | null;
  created_at?: string;
};

export type Plugin = {
  plugin_id: string;
  version: string;
  description: string;
  permissions: string[];
  granted_permissions: string[];
  state: string;
};

export type IntelligenceRecord = { record_id: string; kind: string; name: string; description: string; source: string; attributes: Record<string, unknown> };
export type IntelligenceAgent = { agent_id: string; name: string; purpose: string; capabilities: string[]; enabled: boolean };
export type IntelligenceApproval = { approval_id: string; action: string; status: string; requested_by: string; payload: Record<string, unknown> };
export type IntelligenceSource = { source_id: string; name: string; source_type: string; consent_confirmed: boolean; imported_records: number; last_import_at: string | null };
export type IntelligenceImport = { import_id: string; source_id: string; row_count: number; imported_at: string; status: string };
export type IntelligenceEvent = { event_id: string; event_type: string; subject: string; details: Record<string, unknown>; occurred_at: string };
export type IntelligenceLink = { source_id: string; target_id: string; relation: string };
export type IntelligenceMatch = { record: IntelligenceRecord; score: number; matched_terms: string[] };

const baseUrl = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${baseUrl}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...init?.headers }
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: string } | null;
    throw new Error(body?.detail ?? `API request failed (${response.status})`);
  }
  return response.json() as Promise<T>;
}

export const api = {
  registerAccount: (payload: { email: string; display_name: string; password: string }) =>
    request<AccountUser>("/auth/register", { method: "POST", body: JSON.stringify(payload), credentials: "same-origin" }),
  loginAccount: (payload: { email: string; password: string }) =>
    request<{ user: AccountUser; access_token: string; token_type: string; expires_in: number }>("/auth/login", { method: "POST", body: JSON.stringify(payload), credentials: "same-origin" }),
  currentAccount: () => request<AccountUser>("/auth/me", { credentials: "same-origin" }),
  logoutAccount: () => request<{ logged_out: boolean }>("/auth/logout", { method: "POST", credentials: "same-origin" }),
  health: () => request<{ status: string; service: string }>("/health"),
  entitlements: () => request<EntitlementCatalogue>("/entitlements"),
  providers: () => request<{ providers: string[] }>("/ai/providers"),
  orchestratorSubfunctionSummary: () => request<OrchestratorSubfunctionSummary>("/ai/orchestrator/subfunctions/summary"),
  orchestratorSubfunctions: (options: { area_id?: string; status?: string; limit?: number; offset?: number } = {}) => {
    const params = new URLSearchParams();
    if (options.area_id) params.set("area_id", options.area_id);
    if (options.status) params.set("status", options.status);
    params.set("limit", String(options.limit ?? 25));
    params.set("offset", String(options.offset ?? 0));
    return request<{ items: OrchestratorSubfunction[]; limit: number; offset: number }>("/ai/orchestrator/subfunctions?" + params.toString());
  },
  tasks: () => request<{ tasks: Task[] }>("/tasks?limit=100"),
  modules: () => request<{ modules: Array<{ module_id: string; version: string; state: string }> }>("/kernel/modules"),
  plugins: () => request<{ plugins: Plugin[] }>("/plugins"),
  createTask: (payload: { prompt: string; provider: string; model: string }) =>
    request<Task>("/tasks", { method: "POST", body: JSON.stringify(payload) }),
  runTask: (taskId: string) =>
    request<Task>(`/tasks/${encodeURIComponent(taskId)}/run`, { method: "POST" }),
  picoMetrics: () => request<{ metrics: PicoMetric[] }>("/pico/metrics"),
  picoHistory: (metricId: string) => request<{ metric_id: string; observations: PicoObservation[] }>(`/pico/metrics/${encodeURIComponent(metricId)}?limit=1000`),
  picoSummary: (metricId: string) => request<PicoSummary>(`/pico/metrics/${encodeURIComponent(metricId)}/summary`),
  deletePicoMetric: (metricId: string) => request<{ metric_id: string; deleted_observations: number }>(`/pico/metrics/${encodeURIComponent(metricId)}`, { method: "DELETE" }),
  intelligenceRecords: () => request<{ records: IntelligenceRecord[] }>("/intelligence/records?limit=100"),
  intelligenceRecord: (recordId: string) => request<IntelligenceRecord>(`/intelligence/records/${encodeURIComponent(recordId)}`),
  discoverIntelligence: (query: string) => request<{ results: IntelligenceRecord[] }>(`/intelligence/discover?q=${encodeURIComponent(query)}&limit=100`),
  intelligenceLinks: (recordId?: string) => request<{ links: IntelligenceLink[] }>(`/intelligence/graph/links?limit=100${recordId ? `&record_id=${encodeURIComponent(recordId)}` : ""}`),
  createIntelligenceLink: (payload: { source_id: string; target_id: string; relation: string }) => request<IntelligenceLink>("/intelligence/graph/links", { method: "POST", body: JSON.stringify(payload) }),
  matchIntelligenceRecord: (recordId: string) => request<{ matches: IntelligenceMatch[] }>(`/intelligence/match/${encodeURIComponent(recordId)}?limit=20`),
  registerIntelligenceAgent: (payload: { agent_id: string; name: string; purpose: string; capabilities: string[] }) => request<IntelligenceAgent>("/intelligence/agents", { method: "POST", body: JSON.stringify(payload) }),
  setIntelligenceAgentEnabled: (agentId: string, enabled: boolean) => request<IntelligenceAgent>(`/intelligence/agents/${encodeURIComponent(agentId)}/${enabled ? "enable" : "disable"}`, { method: "POST" }),
  createIntelligenceRecord: (payload: { kind: string; name: string; source: string; attributes: Record<string, unknown> }) => request<IntelligenceRecord>("/intelligence/records", { method: "POST", body: JSON.stringify(payload) }),
  intelligenceAgents: () => request<{ agents: IntelligenceAgent[] }>("/intelligence/agents"),
  intelligenceApprovals: () => request<{ approvals: IntelligenceApproval[] }>("/intelligence/approvals"),
  requestIntelligenceApproval: (payload: { action: string; payload: Record<string, unknown> }) => request<IntelligenceApproval>("/intelligence/approvals", { method: "POST", body: JSON.stringify(payload) }),
  decideIntelligenceApproval: (id: string, payload: { decision: "approved" | "rejected"; note?: string }) => request<IntelligenceApproval>(`/intelligence/approvals/${encodeURIComponent(id)}/decision`, { method: "POST", body: JSON.stringify(payload) }),
  intelligenceEvents: () => request<{ events: IntelligenceEvent[] }>("/intelligence/events?limit=100"),
  importIntelligenceCsv: (payload: { source_id: string; csv_text: string; consent_confirmed: boolean }) => request<{ import_id: string; source_id: string; imported_count: number; skipped_duplicates: number }>("/intelligence/import/csv", { method: "POST", body: JSON.stringify(payload) }),
  intelligenceSources: () => request<{ sources: IntelligenceSource[] }>("/intelligence/sources"),
  intelligenceImports: () => request<{ imports: IntelligenceImport[] }>("/intelligence/imports?limit=100"),
  exportIntelligenceCsv: async () => {
    const response = await fetch(baseUrl + "/intelligence/export.csv");
    if (!response.ok) throw new Error("CSV export failed (" + response.status + ")");
    return response.blob();
  }
};
