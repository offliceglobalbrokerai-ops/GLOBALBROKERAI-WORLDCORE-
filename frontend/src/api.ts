export type OmegaSubfunction = {
  function_id: string;
  parent_function_id: string;
  name: string;
  kind: string;
  sequence: number;
  status: string;
  omega_parent_function_id?: string;
  domain_function_id?: string;
};
export type OmegaFunctionGroup = {
  parent: {
    function_id: string;
    name: string;
    kind: string;
    status: string;
    subfunction_count?: number;
    dependencies?: string[];
    depends_on?: string[];
  };
  subfunctions: OmegaSubfunction[];
  validation: { valid: boolean; subfunction_count: number; [key: string]: unknown };
};
export type OmegaFunctionCatalog = {
  root_function: { function_id: string; name: string; kind: string; status: string };
  main_functions: Array<{ function_id: string; name: string; kind: string; status: string; subfunction_count: number; dependencies?: string[] }>;
  function_groups: OmegaFunctionGroup[];
  total_subfunction_count: number;
  all_links_valid: boolean;
};

export type OmegaStatus = {
  authority: { module_id: string; version: string; state: string };
  readiness: string;
  production_ready: boolean;
  module_count: number;
  enabled_count: number;
  modules: Array<{ module_id: string; version: string; state: string; dependencies: string[] }>;
  service_count: number;
  initialized_service_count: number;
  external_component_count: number;
  agent_count: number;
  central_brain: { version: string; mode: string; execution_enabled: boolean };
  context_intelligence: { decisions: number; module_relations: number; agent_reviews: number; open_conflicts: number };
  agent_fleet: { agent_count: number; agents: Array<OmegaAgentRole & { handler_configured: boolean }>; configured_handler_count: number; max_concurrency: number; queued_count: number; cancelled_count: number; execution_mode: string };
  agent_coordination: { workflow_count: number; status_counts: Record<string, number>; max_step_attempts: number; execution_mode: string; configured_handler_count: number; automatic_execution: boolean };
  external_components: Array<{
    path: string;
    repository: string;
    commit: string;
    role: string;
    integration_state: string;
  }>;
  services: Record<string, { initialized: boolean; implementation: string | null }>;
};

export type OmegaContextConflict = { conflict_id: string; subject: string; description: string; severity: string; source_type: string; source_id: string; status: string; resolution: string | null; created_at: string; resolved_at: string | null };

export type OmegaAuditEntry = {
  sequence: number; event_id: string; actor_id: string; action: string;
  payload: Record<string, unknown>; occurred_at: string;
  previous_hash: string; entry_hash: string;
};
export type OmegaAuditHistory = {
  audit_entries: OmegaAuditEntry[];
  events: Array<{ event_id: string; name: string; payload: Record<string, unknown>; occurred_at: string }>;
  decisions: Array<Record<string, unknown>>;
  agent_reviews: Array<Record<string, unknown>>;
  conflicts: Array<Record<string, unknown>>;
  limit: number; source: string;
};
export type OmegaAuditIntegrity = {
  ok: boolean; entries: number; invalid_sequence: number | null; reason: string | null;
};

export type OmegaAgentRole = {
  agent_id: string; name: string; domain: string; mission: string;
  instructions: string; reports_to: string;
};
export type OmegaWorkflowStep = {
  step_id: string; sequence: number; title: string; agent_id: string;
  purpose: string; depends_on: string[]; state: string; task_id: string | null;
  attempts: number; max_attempts: number; result: unknown; error: string | null;
  contract: { contract_version: string; agent_id: string; agent_name: string; mission: string; role_instructions: string; deliverables: string[]; acceptance_criteria: string[]; dependencies: string[]; max_attempts: number; kernel_capabilities_granted: string[]; requires_operator_review: boolean };
};
export type OmegaWorkflow = {
  workflow_id: string; objective: string; domain: string; risk_level: string;
  status: string; approval_required: boolean; approved_by: string | null;
  plan: OmegaBrainPlan; steps: OmegaWorkflowStep[]; created_at: string; updated_at: string;
  pause_conflict?: OmegaContextConflict;
};

export type OmegaTaskPrioritization = {
  prioritization_id: string; status: string; recommended_next_task_id: string | null;
  execution_authorized: false; human_review_required: true; formula: string;
  ranked_tasks: Array<{ task_id: string; title: string; state: string; impact: number; urgency: number;
    risk: number; dependency_count: number; blocking_others: boolean; actionable: boolean; score: number;
    score_breakdown: Record<string, number> }>;
};

export type OmegaDecisionEvaluation = {
  decision_id: string; subject: string; status: string; recommended_option_id: string | null;
  approval_required: boolean; execution_authorized: false; human_decision_required: true;
  reason_codes: string[]; scoring: { formula: string; weights: Record<string, number>; budget_penalty: number; tie_policy: string };
  ranked_options: Array<{ option_id: string; title: string; score: number; impact: number; confidence: number;
    reversibility: number; risk: number; cost: number; budget_fit: boolean; evidence_refs: string[];
    score_breakdown: Record<string, number> }>;
  stored_decision_id: string; context_conflict: OmegaContextConflict | null;
};

export type OmegaBrainPlan = {
  objective: string; domain: string; risk_level: string; decision: string;
  rationale: string; approval_required: boolean; execution_authorized: boolean;
  steps: Array<{ step_id: string; title: string; owner_agent_id: string; purpose: string; requires_human_approval: boolean; depends_on: string[] }>;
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
export type IntelligenceEvent = { event_id: string; event_type: string; subject: string; details: Record<string, unknown>; occurred_at: string };


export type OmegaWorldTestXProfile = {
  profile_id: string; title: string; description: string; declared_suite_count: number;
  available_suite_count: number; ready: boolean; implemented: boolean; missing_suites: string[];
};
export type OmegaWorldTestXStatus = {
  software: string; suite: string; suite_available: boolean; runner_available: boolean;
  declared_test_count: number; ready: boolean; execution: string; latest_report_available: boolean;
  profiles: OmegaWorldTestXProfile[];
};
export type OmegaWorldTestXReport = {
  status: string; profile?: string; profile_title?: string; suites?: string[];
  started_at: string; finished_at: string; duration_seconds: number;
  counts: Record<string, number>; collected_result_count: number;
  tests: Array<{ nodeid: string; phase: string; outcome: string; duration_seconds: number; message: string }>;
  performance_metrics?: Record<string, number> | null;
  limitations: string[];
};
export type OmegaWorldTestXRun = {
  report: OmegaWorldTestXReport; process_exit_code: number; stdout: string; stderr: string;
};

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
  omegaWorldTestXStatus: () => request<OmegaWorldTestXStatus>("/omega-world-test-x/status"),
  omegaWorldTestXLatest: () => request<{ report: OmegaWorldTestXReport }>("/omega-world-test-x/latest"),
  omegaWorldTestXRun: () => request<OmegaWorldTestXRun>("/omega-world-test-x/run", { method: "POST" }),
  omegaWorldTestXRunProfile: (profileId: string) => request<OmegaWorldTestXRun>(`/omega-world-test-x/run/${encodeURIComponent(profileId)}`, { method: "POST" }),
  health: () => request<{ status: string; service: string }>("/health"),
  omegaStatus: () => request<OmegaStatus>("/omega/status"),
  omegaFunctions: () => request<OmegaFunctionCatalog>("/omega/functions"),
  omegaEvaluateDecision: (payload: { subject: string; options: Array<Record<string, unknown>>; budget?: number }) => request<OmegaDecisionEvaluation>("/omega/decisions/evaluate", { method: "POST", body: JSON.stringify(payload) }),
  omegaPrioritizeTasks: (tasks: Array<Record<string, unknown>>) => request<OmegaTaskPrioritization>("/omega/decisions/prioritize", { method: "POST", body: JSON.stringify({ tasks }) }),
  omegaBrainPlan: (objective: string) => request<OmegaBrainPlan>("/omega/brain/plan", { method: "POST", body: JSON.stringify({ objective }) }),
  omegaAgents: () => request<{ agents: OmegaAgentRole[] }>("/omega/agents"),
  omegaRunAgents: () => request<{ count: number; tasks: Array<{ task_id: string; agent_id: string; state: string; result: unknown; error: string | null }> }>("/omega/agents/run", { method: "POST" }),
  omegaWorkflows: () => request<{ workflows: OmegaWorkflow[] }>("/omega/workflows?limit=100"),
  omegaCreateWorkflow: (objective: string, max_attempts = 3) => request<OmegaWorkflow>("/omega/workflows", { method: "POST", body: JSON.stringify({ objective, max_attempts }) }),
  omegaWorkflow: (workflowId: string) => request<OmegaWorkflow>(`/omega/workflows/${encodeURIComponent(workflowId)}`),
  omegaApproveWorkflow: (workflowId: string, approved_by: string) => request<OmegaWorkflow>(`/omega/workflows/${encodeURIComponent(workflowId)}/approve`, { method: "POST", body: JSON.stringify({ approved_by }) }),
  omegaDispatchWorkflow: (workflowId: string) => request<OmegaWorkflow>(`/omega/workflows/${encodeURIComponent(workflowId)}/dispatch`, { method: "POST" }),
  omegaReconcileWorkflow: (workflowId: string) => request<OmegaWorkflow>(`/omega/workflows/${encodeURIComponent(workflowId)}/reconcile`, { method: "POST" }),
  omegaRetryWorkflowStep: (workflowId: string, stepId: string) => request<OmegaWorkflow>(`/omega/workflows/${encodeURIComponent(workflowId)}/steps/${encodeURIComponent(stepId)}/retry`, { method: "POST" }),
  omegaReviewWorkflowStep: (workflowId: string, stepId: string, outcome: "accepted" | "rejected" | "needs_revision", findings = "", reviewer = "operator") => request<OmegaWorkflow>(`/omega/workflows/${encodeURIComponent(workflowId)}/steps/${encodeURIComponent(stepId)}/review`, { method: "POST", body: JSON.stringify({ outcome, findings, reviewer }) }),
  omegaPauseWorkflow: (workflowId: string, description: string, severity = "high") => request<OmegaWorkflow>(`/omega/workflows/${encodeURIComponent(workflowId)}/pause`, { method: "POST", body: JSON.stringify({ description, severity }) }),
  omegaResumeWorkflow: (workflowId: string) => request<OmegaWorkflow>(`/omega/workflows/${encodeURIComponent(workflowId)}/resume`, { method: "POST" }),
  omegaCancelWorkflow: (workflowId: string) => request<OmegaWorkflow>(`/omega/workflows/${encodeURIComponent(workflowId)}/cancel`, { method: "POST" }),
  omegaContextConflicts: () => request<{ conflicts: OmegaContextConflict[] }>("/omega/context/conflicts?status=open&limit=50"),
  omegaResolveContextConflict: (conflictId: string, resolution: string) => request<OmegaContextConflict>(`/omega/context/conflicts/${encodeURIComponent(conflictId)}/resolve`, { method: "POST", body: JSON.stringify({ resolution, status: "resolved" }) }),
  omegaAuditHistory: (filters: { limit?: number; action?: string; actor?: string; search?: string } = {}) => {
    const params = new URLSearchParams();
    if (filters.limit) params.set("limit", String(filters.limit));
    if (filters.action) params.set("action", filters.action);
    if (filters.actor) params.set("actor", filters.actor);
    if (filters.search) params.set("search", filters.search);
    return request<OmegaAuditHistory>(`/omega/audit/history?${params.toString()}`);
  },
  omegaAuditIntegrity: () => request<OmegaAuditIntegrity>("/omega/audit/integrity"),
  omegaModuleGraph: () => request<{ nodes: Array<{ module_id: string; version: string; state: string }>; edges: Array<{ source_module: string; target_module: string; relation: string }>; source: string }>("/omega/context/module-graph"),
  omegaRecordDecision: (payload: { subject: string; decision: string; rationale?: string; actor?: string }) => request<{ decision_id: string; conflict: OmegaContextConflict | null }>("/omega/context/decisions", { method: "POST", body: JSON.stringify(payload) }),
  omegaSetModuleState: (moduleId: string, enabled: boolean) =>
    request<{ authority: string; module_id: string; state: string }>(`/omega/modules/${encodeURIComponent(moduleId)}/${enabled ? "enable" : "disable"}`, { method: "POST" }),
  entitlements: () => request<EntitlementCatalogue>("/entitlements"),
  providers: () => request<{ providers: string[] }>("/ai/providers"),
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
    const response = await fetch(baseUrl + "/intelligence/export.csv");
    if (!response.ok) throw new Error("CSV export failed (" + response.status + ")");
    return response.blob();
  }
};
