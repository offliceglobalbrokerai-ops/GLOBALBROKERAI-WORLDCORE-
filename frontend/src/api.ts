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

export type KernelHealthReport = {
  status: string;
  ok: boolean;
  checks: Record<string, Record<string, unknown> & { ok?: boolean }>;
};
export type KernelDoctorReport = {
  component: string;
  generated_at: string;
  status: string;
  ok: boolean;
  read_only: boolean;
  summary: Record<string, number>;
  findings: Array<{ check: string; severity: string; title: string; recommendation: string; evidence: Record<string, unknown>; automatic_repair: boolean; priority?: string; priority_score?: number; priority_rank?: number; priority_reason?: string }>;
  priority_summary?: { model: string; score_semantics: string; counts: Record<string, number> };
  health: KernelHealthReport | null;
};
export type KernelRepairProposal = {
  finding: string;
  severity: string;
  priority: string;
  priority_score: number;
  priority_rank: number;
  priority_reason: string;
  priority_floor_applied: boolean;
  reported_severity: string;
  priority_model: string;
  operation: string;
  risk: string;
  reversible: boolean;
  executable: boolean;
  requires_approval: boolean;
  recommendation: string;
  execution_note: string;
};
export type KernelRepairPlan = {
  plan_id: string;
  status: string;
  diagnostic_status: string;
  proposals: KernelRepairProposal[];
  plan_digest: string;
  approval: { approver_id: string; plan_digest: string } | null;
  execution: Record<string, unknown> | null;
};

export type KernelRecoveryFinding = {
  check: string;
  severity: string;
  priority: string;
  priority_score: number;
  priority_rank: number;
  title: string;
  recommendation: string;
  proposed_operation: string;
  requires_operator_approval: boolean;
  executable: boolean;
  evidence: Record<string, unknown>;
};
export type KernelRecoveryAssessment = {
  assessment_version: string;
  as_of: string;
  status: string;
  read_only: boolean;
  consistency: string;
  automatic_recovery_performed: boolean;
  automatic_actions_enabled: boolean;
  health_status: string;
  execution_status_counts: Record<string, number>;
  stale_execution_count: number;
  repair_plan_status_counts: Record<string, number>;
  pending_snapshot_cleanup_count: number;
  findings: KernelRecoveryFinding[];
  operator_notice: string;
};

export type KernelAuditEntry = Record<string, unknown>;
export type KernelEventEntry = Record<string, unknown>;
export type KernelLicenseFeatureStatus = {
  feature: string;
  allowed: boolean;
  reason: string;
};
export type KernelLicenseStatus = {
  configured: boolean;
  installed: boolean;
  reason?: string;
  valid?: boolean;
  license_id?: string | null;
  edition?: string | null;
  customer_id?: string | null;
  tenant_id?: string | null;
  expires_at?: string | null;
  features?: KernelLicenseFeatureStatus[];
  revocation_sequence?: number | null;
  revoked_count?: number;
};

export type KernelStatus = {
  status: string; modules_total: number; modules_enabled: number;
  capability_grants: number; event_subscribers: number; persistence: string;
  execution: string; execution_recovery_enabled: boolean;
  worker_pool: Record<string, unknown>;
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

export type CommerceOffering = {
  offering_id: string;
  name: string;
  availability: "available" | "planned" | "beta" | "retired";
  billing_model: string;
  permanently_free: boolean;
};

export const api = {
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
  kernelStatus: () => request<KernelStatus>("/kernel/status"),
  kernelLicenseStatus: () => request<KernelLicenseStatus>("/kernel/license/status"),
  kernelInstallLicense: (document: Record<string, unknown>, tenant_id: string | null) =>
    request<Record<string, unknown>>("/kernel/license/install", { method: "POST", body: JSON.stringify({ document, tenant_id }) }),
  kernelInstallLicenseRevocations: (document: Record<string, unknown>) =>
    request<Record<string, unknown>>("/kernel/license/revocations", { method: "POST", body: JSON.stringify({ document }) }),
  kernelHealth: () => request<KernelHealthReport>("/kernel/health"),
  kernelSelfDoctor: () => request<KernelDoctorReport>("/kernel/self-doctor"),
  kernelRecoveryAssessment: () => request<KernelRecoveryAssessment>("/kernel/recovery-assessment"),
  kernelCreateRepairPlan: () => request<KernelRepairPlan>("/kernel/repair-plans", { method: "POST" }),
  kernelGetRepairPlan: (id: string) => request<KernelRepairPlan>(`/kernel/repair-plans/${encodeURIComponent(id)}`),
  kernelApproveRepairPlan: (id: string, plan_digest: string) =>
    request<KernelRepairPlan>(`/kernel/repair-plans/${encodeURIComponent(id)}/approve`, { method: "POST", body: JSON.stringify({ plan_digest }) }),
  kernelExecuteRepairPlan: (id: string) =>
    request<KernelRepairPlan>(`/kernel/repair-plans/${encodeURIComponent(id)}/execute`, { method: "POST" }),
  kernelRollbackRepairPlan: (id: string) =>
    request<KernelRepairPlan>(`/kernel/repair-plans/${encodeURIComponent(id)}/rollback`, { method: "POST" }),
  kernelAuditIntegrity: () => request<Record<string, unknown>>("/kernel/audit/integrity"),
  kernelAudit: () => request<{ entries: KernelAuditEntry[] }>("/kernel/audit?limit=20"),
  kernelEvents: () => request<{ events: KernelEventEntry[] }>("/kernel/events?limit=20"),
  kernelCapabilities: () => request<{ grants: Record<string, string[]> }>("/kernel/capabilities"),

  kernelRegisterModule: (payload: { module_id: string; version: string; dependencies: string[] }) =>
    request<{ module_id: string; version: string; state: string; dependencies: string[] }>("/kernel/modules", { method: "POST", body: JSON.stringify(payload) }),
  kernelEnableModule: (moduleId: string) =>
    request<{ module_id: string; state: string }>(`/kernel/modules/${encodeURIComponent(moduleId)}/enable`, { method: "POST" }),
  kernelDisableModule: (moduleId: string) =>
    request<{ module_id: string; state: string }>(`/kernel/modules/${encodeURIComponent(moduleId)}/disable`, { method: "POST" }),
  kernelUnregisterModule: (moduleId: string) =>
    request<{ module_id: string; unregistered: boolean }>(`/kernel/modules/${encodeURIComponent(moduleId)}`, { method: "DELETE" }),
  kernelGrantCapability: (moduleId: string, capability: string) =>
    request<{ module_id: string; capability: string; granted: boolean; changed: boolean }>(`/kernel/modules/${encodeURIComponent(moduleId)}/capabilities/grant`, { method: "POST", body: JSON.stringify({ capability }) }),
  kernelRevokeCapability: (moduleId: string, capability: string) =>
    request<{ module_id: string; capability: string; revoked: boolean }>(`/kernel/modules/${encodeURIComponent(moduleId)}/capabilities/revoke`, { method: "POST", body: JSON.stringify({ capability }) }),
  kernelConfig: () => request<{ settings: Array<{ key: string; value: unknown; updated_at?: string }> }>("/kernel/config"),
  kernelSetConfig: (key: string, value: unknown) =>
    request<{ key: string; value: unknown }>(`/kernel/config/${encodeURIComponent(key)}`, { method: "PUT", body: JSON.stringify({ value }) }),
  kernelDeleteConfig: (key: string) =>
    request<{ key: string; deleted: boolean }>(`/kernel/config/${encodeURIComponent(key)}`, { method: "DELETE" }),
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
    const response = await fetch(baseUrl + "/intelligence/export.csv");
    if (!response.ok) throw new Error("CSV export failed (" + response.status + ")");
    return response.blob();
  }
};
