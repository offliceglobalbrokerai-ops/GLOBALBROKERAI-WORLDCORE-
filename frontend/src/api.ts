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
  health: () => request<{ status: string; service: string }>("/health"),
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
  deletePicoMetric: (metricId: string) => request<{ metric_id: string; deleted_observations: number }>(`/pico/metrics/${encodeURIComponent(metricId)}`, { method: "DELETE" })
};
