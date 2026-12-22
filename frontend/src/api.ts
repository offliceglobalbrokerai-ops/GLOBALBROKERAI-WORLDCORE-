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


export type WorkforceWorker = {
  worker_id: string; name: string; description: string; capabilities: string[];
  supported_tasks: string[]; status: string; autonomy_level: string; version: string;
};
export type WorkforceStep = { step_id: string; title: string; description: string; worker_id?: string; worker_name?: string };
export type WorkforceRequest = {
  request_id: string; owner_id: string; objective: string; task_type: string;
  worker_ids: string[]; plan: WorkforceStep[]; provider: string; model: string;
  action_type: string; status: string; current_step: number; result?: string | null; error_code?: string | null;
  created_at: string; updated_at: string;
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
export type IntelligenceEvent = { event_id: string; event_type: string; subject: string; details: Record<string, unknown>; occurred_at: string };

const baseUrl = (import.meta.env.VITE_API_BASE_URL ?? "").replace(/\/$/, "");

let sessionToken: string | null = typeof window === "undefined"
  ? null
  : window.localStorage.getItem("worldcore.session.token");

export function setSessionToken(token: string | null): void {
  sessionToken = token;
  if (typeof window === "undefined") return;
  if (token) window.localStorage.setItem("worldcore.session.token", token);
  else window.localStorage.removeItem("worldcore.session.token");
}

export type Account = { user_id: string; email: string; display_name: string };
export type PersonalIntegration = {
  provider_id: string;
  display_name: string;
  category: string;
  mode: string;
  capabilities: string[];
  access_note: string;
  requires_user_consent: boolean;
  granted_scopes: string[];
  connection_status: "not_connected" | "consented_not_connected" | string;
};
export type PersonalPlan = {
  status: string;
  message: string;
  command: string;
  plan: {
    intent: string;
    provider_id: string | null;
    capability: string | null;
    risk: string;
    requires_confirmation: boolean;
    status: string;
    explanation: string;
  };
  decision: { allowed: boolean; requires_confirmation: boolean; reason: string };
  execution: string;
};

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  headers.set("Content-Type", "application/json");
  if (sessionToken) headers.set("Authorization", `Bearer ${sessionToken}`);
  const response = await fetch(`${baseUrl}${path}`, {
    ...init,
    headers
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: string } | null;
    throw new Error(body?.detail ?? `API request failed (${response.status})`);
  }
  return response.json() as Promise<T>;
}

export type CommerceOffering = {
  offering_id: string;
  name: string;
  availability: "available" | "planned" | "beta" | "retired";
  billing_model: string;
  permanently_free: boolean;
};

export const api = {
  register: (payload: { email: string; display_name: string; password: string }) =>
    request<Account>("/auth/register", { method: "POST", body: JSON.stringify(payload) }),
  login: (payload: { email: string; password: string }) =>
    request<{ user: Account; access_token: string; token_type: string; expires_in: number }>(
      "/auth/login", { method: "POST", body: JSON.stringify(payload) }
    ),
  currentAccount: () => request<Account>("/auth/me"),
  logout: () => request<{ logged_out: boolean }>("/auth/logout", { method: "POST" }),
  personalIntegrations: () =>
    request<{ integrations: PersonalIntegration[] }>("/personal/integrations"),
  grantPersonalConsent: (providerId: string, scopes: string[]) =>
    request<{ provider_id: string; granted_scopes: string[]; connection_status: string; notice: string }>(
      `/personal/integrations/${encodeURIComponent(providerId)}/consent`,
      { method: "PUT", body: JSON.stringify({ scopes, consent_confirmed: true }) }
    ),
  revokePersonalConsent: (providerId: string) =>
    request<{ provider_id: string; revoked_scope_count: number; connection_status: string }>(
      `/personal/integrations/${encodeURIComponent(providerId)}/consent`,
      { method: "DELETE" }
    ),
  planPersonalRequest: (text: string) =>
    request<PersonalPlan>("/personal/assistant/plan", {
      method: "POST", body: JSON.stringify({ text })
    }),
  commerceOfferings: () => request<{ offerings: CommerceOffering[]; sellable_offering_ids: string[]; checkout_enabled: boolean }>("/commerce/offerings"),
  health: () => request<{ status: string; service: string }>("/health"),
  entitlements: () => request<EntitlementCatalogue>("/entitlements"),
  providers: () => request<{ providers: string[] }>("/ai/providers"),
  workforceWorkers: () => request<{ workers: WorkforceWorker[] }>("/workforce/workers"),
  workforceRequests: () => request<{ requests: WorkforceRequest[] }>("/workforce/requests?limit=50"),
  createWorkforceRequest: (payload: { objective: string; task_type: string; provider: string; model: string; worker_ids: string[]; action_type: string }) =>
    request<WorkforceRequest>("/workforce/requests", { method: "POST", body: JSON.stringify(payload) }),
  runWorkforceRequest: (id: string) => request<WorkforceRequest>(`/workforce/requests/${encodeURIComponent(id)}/run`, { method: "POST" }),
  cancelWorkforceRequest: (id: string) => request<WorkforceRequest>(`/workforce/requests/${encodeURIComponent(id)}/cancel`, { method: "POST" }),
  decideWorkforceRequest: (id: string, decision: "approved" | "rejected", note = "") =>
    request<WorkforceRequest>(`/workforce/requests/${encodeURIComponent(id)}/decision`, { method: "POST", body: JSON.stringify({ decision, note }) }),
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
  createIntelligenceRecord: (payload: { kind: string; name: string; source: string; attributes: Record<string, unknown> }) => request<IntelligenceRecord>("/intelligence/records", { method: "POST", body: JSON.stringify(payload) }),
  intelligenceAgents: () => request<{ agents: IntelligenceAgent[] }>("/intelligence/agents"),
  intelligenceApprovals: () => request<{ approvals: IntelligenceApproval[] }>("/intelligence/approvals"),
  decideIntelligenceApproval: (id: string, payload: { decision: "approved" | "rejected"; decided_by: string }) => request<IntelligenceApproval>(`/intelligence/approvals/${encodeURIComponent(id)}/decision`, { method: "POST", body: JSON.stringify(payload) }),
  intelligenceEvents: () => request<{ events: IntelligenceEvent[] }>("/intelligence/events?limit=100"),
  importIntelligenceCsv: (payload: { source_id: string; csv_text: string; consent_confirmed: boolean }) => request<{ import_id: string; source_id: string; imported_count: number; skipped_duplicates: number }>("/intelligence/import/csv", { method: "POST", body: JSON.stringify(payload) }),
  intelligenceSources: () => request<{ sources: IntelligenceSource[] }>("/intelligence/sources"),
  exportIntelligenceCsv: async () => {
    const headers = new Headers();
    if (sessionToken) headers.set("Authorization", `Bearer ${sessionToken}`);
    const response = await fetch(baseUrl + "/intelligence/export.csv", { headers });
    if (!response.ok) throw new Error("CSV export failed (" + response.status + ")");
    return response.blob();
  }
};
