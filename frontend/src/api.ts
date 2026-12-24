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
  mission_contract_id?: string | null;
  impact_approval_id?: string | null;
  attempt_count?: number;
};

export type MissionContract = {
  mission_id: string;
  module_id: string;
  purpose: string;
  capabilities: string[];
  forbidden_actions: string[];
  expires_at: string;
  max_steps: number;
  max_cost_units: number;
  max_impact_units: number;
  used_steps: number;
  used_cost_units: number;
  used_impact_units: number;
  status: "active" | "revoked" | string;
};

export type ImpactPreviewResult = {
  decision: "allow" | "approval_required" | "block";
  risk: "low" | "medium" | "high" | "critical";
  risk_points: number;
  risk_factors: string[];
  approval_required: boolean;
  reasons: string[];
  mitigations: string[];
  mission_id: string;
  action: string;
  target: string;
  estimated_steps: number;
  estimated_cost_units: number;
  estimated_impact_units: number;
  budget_snapshot: null | {
    steps: { used: number; maximum: number; remaining: number; requested: number };
    cost: { used: number; maximum: number; remaining: number; requested: number };
    impact: { used: number; maximum: number; remaining: number; requested: number };
  };
  dependency_graph: {
    status: "not_provided" | "invalid" | "target_not_in_graph" | "analyzed";
    nodes: Array<{ id: string; label: string; kind: string; criticality: string }>;
    edges: Array<{ source: string; target: string; relation: string }>;
    changed_node: string | null;
    upstream: string[];
    downstream: string[];
    affected_nodes: string[];
    critical_path: string[];
    warnings: string[];
  };
  approval_policy: {
    medium_risk_or_higher_requires_human_approval: boolean;
    risk_thresholds: { low: string; medium: string; high: string; critical: string };
    approval_window_minutes: number;
  };
  budget_consumed: false;
  execution_started: false;
  model: string;
  preview_id: string;
  plan_hash: string;
  requested_by: string;
  decided_by?: string | null;
  approval_status: "pending" | "approved" | "rejected" | "not_required" | "expired" | string;
  expires_at: string;
};

export type ImpactPreviewHistoryRecord = {
  preview_id: string;
  tenant_id: string | null;
  mission_id: string;
  plan_hash: string;
  decision: string;
  approval_status: string;
  created_at: string;
  expires_at: string;
  requested_by: string;
  decided_by: string | null;
};

export type KernelEvent = { event_id: string; name: string; payload: Record<string, unknown>; occurred_at: string };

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

export function setApiAccessToken(token: string | null) {
  if (typeof window === "undefined") return;
  if (token) window.sessionStorage.setItem("worldcore_access_token", token);
  else window.sessionStorage.removeItem("worldcore_access_token");
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${baseUrl}${path}`, {
    ...init,
    headers: { "Content-Type": "application/json", ...(typeof window !== "undefined" && window.sessionStorage.getItem("worldcore_access_token") ? { Authorization: `Bearer ${window.sessionStorage.getItem("worldcore_access_token")}` } : {}), ...init?.headers }
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: string } | null;
    throw new Error(body?.detail ?? `API request failed (${response.status})`);
  }
  return response.json() as Promise<T>;
}

export const api = {
  registerAccount: (payload: { email: string; display_name: string; password: string }) =>
    request<{ user_id: string; email: string; display_name: string }>("/auth/register", { method: "POST", body: JSON.stringify(payload) }),
  loginAccount: (payload: { email: string; password: string }) =>
    request<{ user: { user_id: string; email: string; display_name: string }; access_token: string; token_type: string; expires_in: number }>("/auth/login", { method: "POST", body: JSON.stringify(payload) }),
  currentAccount: () =>
    request<{ user_id: string; email: string; display_name: string }>("/auth/me"),
  logoutAccount: () =>
    request<{ logged_out: boolean }>("/auth/logout", { method: "POST" }),
  organizations: () =>
    request<{ organizations: Array<{ organization_id: string; name: string; role?: string }> }>("/organizations"),
  organizationMembers: (organizationId: string) =>
    request<{ members: Array<{ user_id: string; role: "owner" | "admin" | "member" | "viewer" }> }>(`/organizations/${encodeURIComponent(organizationId)}/members`),
  createOrganization: (name: string) =>
    request<{ organization_id: string; name: string }>("/organizations", { method: "POST", body: JSON.stringify({ name }) }),
  tenantPlugins: (organizationId: string) =>
    request<{ plugins: Array<{ plugin_id: string; version: string; description: string; permissions: string[]; granted_permissions: string[] }> }>(`/organizations/${encodeURIComponent(organizationId)}/plugins`),
  tenantPluginPackages: (organizationId: string, pluginId: string) =>
    request<{ packages: Array<{ version: string; status?: string; sha256?: string }> }>(`/organizations/${encodeURIComponent(organizationId)}/plugins/${encodeURIComponent(pluginId)}/packages`),
  health: () => request<{ status: string; service: string }>("/health"),
  entitlements: () => request<EntitlementCatalogue>("/entitlements"),
  providers: () => request<{ providers: string[] }>("/ai/providers"),
  tasks: () => request<{ tasks: Task[] }>("/tasks?limit=100"),
  modules: () => request<{ modules: Array<{ module_id: string; version: string; state: string }> }>("/kernel/modules"),
  plugins: () => request<{ plugins: Plugin[] }>("/plugins"),
  kernelEvents: () => request<{ events: KernelEvent[] }>("/kernel/events?limit=100"),
  registerPlugin: (payload: { plugin_id: string; version: string; description: string; permissions: string[] }) =>
    request<Plugin>("/plugins", { method: "POST", body: JSON.stringify(payload) }),
  enablePlugin: (pluginId: string) =>
    request<Plugin>(`/plugins/${encodeURIComponent(pluginId)}/enable`, { method: "POST" }),
  disablePlugin: (pluginId: string) =>
    request<Plugin>(`/plugins/${encodeURIComponent(pluginId)}/disable`, { method: "POST" }),
  grantPluginPermission: (pluginId: string, permission: string) =>
    request<Plugin>(`/plugins/${encodeURIComponent(pluginId)}/permissions/grant`, { method: "POST", body: JSON.stringify({ permission }) }),
  revokePluginPermission: (pluginId: string, permission: string) =>
    request<Plugin>(`/plugins/${encodeURIComponent(pluginId)}/permissions/revoke`, { method: "POST", body: JSON.stringify({ permission }) }),
  authorizePlugin: (pluginId: string, payload: { mission_id: string; permission: string; action: string; steps?: number; cost_units?: number; impact_units?: number }) =>
    request<{ authorized: boolean; execution_started: false; message: string; mission: MissionContract; receipt: { receipt_id: string; event_type: string; receipt_hash: string } }>(`/plugins/${encodeURIComponent(pluginId)}/authorize`, { method: "POST", body: JSON.stringify(payload) }),
  tenantMissions: (organizationId: string) =>
    request<{ missions: MissionContract[] }>(`/organizations/${encodeURIComponent(organizationId)}/missions`),
  tenantMission: (organizationId: string, missionId: string) =>
    request<MissionContract>(`/organizations/${encodeURIComponent(organizationId)}/missions/${encodeURIComponent(missionId)}`),
  revokeTenantMission: (organizationId: string, missionId: string) =>
    request<{ mission_id: string; revoked: boolean }>(`/organizations/${encodeURIComponent(organizationId)}/missions/${encodeURIComponent(missionId)}/revoke`, { method: "POST" }),
  tenantMissionEvidence: (organizationId: string, limit = 100) =>
    request<{ receipts: Array<{ sequence: number; receipt_id: string; tenant_id?: string | null; occurred_at: string; mission_id: string; event_type: string; actor_id: string; details: Record<string, unknown>; previous_hash: string; receipt_hash: string }>; verification: { valid: boolean; checked: number; head_hash?: string; broken_at?: number; reason?: string | null } }>(`/organizations/${encodeURIComponent(organizationId)}/missions/evidence?limit=${Math.max(1, Math.min(500, Math.floor(limit)))}`),
  verifyTenantMissionEvidence: (organizationId: string) =>
    request<{ valid: boolean; checked: number; head_hash?: string; broken_at?: number; reason?: string | null }>(`/organizations/${encodeURIComponent(organizationId)}/missions/evidence/verify`),
  createTenantPluginMission: (organizationId: string, payload: { module_id: string; purpose: string; capabilities: string[]; forbidden_actions?: string[]; expires_at: string; max_steps?: number; max_cost_units?: number; max_impact_units?: number }) =>
    request<MissionContract>(`/organizations/${encodeURIComponent(organizationId)}/missions`, { method: "POST", body: JSON.stringify(payload) }),
  executeTenantPlugin: (organizationId: string, pluginId: string, payload: { mission_id: string; version: string; permission: string; action: string; payload?: Record<string, unknown> }) =>
    request<{ executed: boolean; sandbox_launcher_used: boolean; os_isolation_verified: boolean; return_code: number; output: Record<string, unknown>; mission: MissionContract; receipt: { receipt_id: string; event_type: string; receipt_hash: string } }>(`/organizations/${encodeURIComponent(organizationId)}/plugins/${encodeURIComponent(pluginId)}/execute`, { method: "POST", body: JSON.stringify(payload) }),
  unregisterPlugin: (pluginId: string) =>
    request<{ plugin_id: string; unregistered: boolean }>(`/plugins/${encodeURIComponent(pluginId)}`, { method: "DELETE" }),
  createTask: (payload: { prompt: string; provider: string; model: string; mission_contract_id?: string; impact_approval_id?: string }) =>
    request<Task>("/tasks", { method: "POST", body: JSON.stringify(payload) }),
  runTask: (taskId: string) =>
    request<Task>(`/tasks/${encodeURIComponent(taskId)}/run`, { method: "POST" }),
  retryTask: (taskId: string, impactApprovalId?: string) =>
    request<Task>(`/tasks/${encodeURIComponent(taskId)}/retry`, {
      method: "POST",
      body: JSON.stringify({ impact_approval_id: impactApprovalId ?? null })
    }),
  taskAttempts: (taskId: string) =>
    request<{ task_id: string; attempts: Array<{ attempt_id: number; attempt_number: number; status: string; started_at: string; finished_at?: string | null; error?: string | null }> }>(`/tasks/${encodeURIComponent(taskId)}/attempts`),
  getTask: (taskId: string) =>
    request<Task>(`/tasks/${encodeURIComponent(taskId)}`),
  impactPreviewHistory: (limit = 50) =>
    request<{ previews: ImpactPreviewHistoryRecord[] }>(`/omniogen/impact-previews?limit=${Math.max(1, Math.min(200, Math.floor(limit)))}`),
  getImpactPreviewHistoryItem: (previewId: string) =>
    request<ImpactPreviewHistoryRecord>(`/omniogen/impact-previews/${encodeURIComponent(previewId)}`),
  previewImpact: (payload: { mission_id: string; action: string; target: string; capability: string; estimated_steps: number; estimated_cost_units: number; estimated_impact_units: number; reversibility: "reversible" | "partially_reversible" | "irreversible"; external_side_effect: boolean; data_sensitivity: "public" | "internal" | "confidential" | "restricted"; context?: Record<string, unknown> }) =>
    request<ImpactPreviewResult>("/omniogen/impact-preview", { method: "POST", body: JSON.stringify(payload) }),
  decideImpactPreview: (previewId: string, decision: "approved" | "rejected") =>
    request<{ preview_id: string; approval_status: string; decided_by: string }>(`/omniogen/impact-preview/${encodeURIComponent(previewId)}/decision`, { method: "POST", body: JSON.stringify({ decision }) }),
  missions: () => request<{ missions: MissionContract[] }>("/omniogen/missions"),
  createMission: (payload: { module_id: string; purpose: string; capabilities: string[]; forbidden_actions: string[]; expires_at: string; max_steps: number; max_cost_units: number; max_impact_units: number }) =>
    request<MissionContract>("/omniogen/missions", { method: "POST", body: JSON.stringify(payload) }),
  authorizeMission: (missionId: string, payload: { capability: string; action: string; steps?: number; cost_units?: number; impact_units?: number }) =>
    request<{ authorized: boolean; mission: MissionContract }>(`/omniogen/missions/${encodeURIComponent(missionId)}/authorize`, { method: "POST", body: JSON.stringify(payload) }),
  revokeMission: (missionId: string) =>
    request<{ mission_id: string; revoked: boolean }>(`/omniogen/missions/${encodeURIComponent(missionId)}/revoke`, { method: "POST" }),
  executionEvidence: (limit = 100) => request<{ receipts: Array<{ sequence: number; receipt_id: string; occurred_at: string; mission_id: string; event_type: string; actor_id: string; details: Record<string, unknown>; previous_hash: string; receipt_hash: string }>; verification: { valid: boolean; checked: number; head_hash?: string; broken_at?: number; reason?: string | null } }>(`/omniogen/missions/evidence?limit=${Math.max(1, Math.min(500, Math.floor(limit)))}`),
  verifyExecutionEvidence: () => request<{ valid: boolean; checked: number; head_hash?: string; broken_at?: number; reason?: string | null }>("/omniogen/missions/evidence/verify"),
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
    const response = await fetch(baseUrl + "/intelligence/export.csv");
    if (!response.ok) throw new Error("CSV export failed (" + response.status + ")");
    return response.blob();
  }
};
