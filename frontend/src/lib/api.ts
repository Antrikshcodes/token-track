export type Overview = {
  total_tokens: number;
  input_tokens: number;
  output_tokens: number;
  event_count: number;
  session_count: number;
  inference_duration_ms: number;
  known_token_events: number;
  unknown_token_events: number;
};

export type ProviderUsage = {
  provider_id: number;
  provider: string;
  total_tokens: number;
  event_count: number;
  unknown_token_events: number;
  share: number;
};

export type ModelUsage = {
  model_id: number;
  model: string;
  provider: string;
  total_tokens: number;
  event_count: number;
  average_tokens_per_request: number;
  unknown_token_events: number;
};

export type TimeBucket = { period: string; total_tokens: number; event_count: number; unknown_token_events: number };
export type DashboardData = { overview: Overview; providers: ProviderUsage[]; models: ModelUsage[]; daily: TimeBucket[] };

export type OllamaConnectionStatus = "connected" | "disconnected" | "connecting" | "error";

export type OllamaStatus = {
  status: OllamaConnectionStatus;
  endpoint: string;
  reachable: boolean;
  version: string | null;
  installed_model_count: number;
  last_checked_at: string | null;
  last_synced_at: string | null;
  last_error: string | null;
  collection_scope: string;
  observation_note: string;
};

export type OllamaSyncResult = {
  status: OllamaConnectionStatus;
  endpoint: string;
  synced_at: string | null;
  models_discovered: number;
  models_added: number;
  models_updated: number;
  models_removed: number;
  error: string | null;
};

export type OllamaModelUsage = {
  model_id: number;
  model_name: string;
  model_identifier: string;
  family: string | null;
  parameter_size: string | null;
  quantization_level: string | null;
  is_installed: boolean;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  request_count: number;
  average_inference_duration_ms: number | null;
  unknown_token_events: number;
};

export type OllamaUsageOverview = {
  total_input_tokens: number;
  total_output_tokens: number;
  total_tokens: number;
  total_requests: number;
  average_inference_duration_ms: number | null;
  verified_requests: number;
  partial_or_unavailable_requests: number;
};

export type OllamaUsageResponse = {
  overview: OllamaUsageOverview;
  models: OllamaModelUsage[];
};

export type OllamaActivityItem = {
  id: number;
  event_id: string;
  model: string;
  input_tokens: number | null;
  output_tokens: number | null;
  total_tokens: number | null;
  inference_duration_ms: number | null;
  started_at: string;
  completed_at: string | null;
  tracking_source: string;
  accuracy_status: string;
  partial_telemetry: boolean;
  stream: boolean;
  endpoint: string | null;
  error: string | null;
};

export type OllamaActivityResponse = {
  items: OllamaActivityItem[];
  total: number;
  limit: number;
  offset: number;
};

export type OllamaDashboardData = {
  status: OllamaStatus;
  usage: OllamaUsageResponse;
  activity: OllamaActivityResponse;
};

export type CloudProviderSummary = {
  provider_id: string;
  display_name: string;
  provider_type: string;
  endpoint: string;
  status: string;
  configured: boolean;
  masked_key: string | null;
  credential_source: "env" | "local_store" | "none";
  model_count: number;
  request_count: number;
  total_tokens: number;
  last_checked_at: string | null;
  last_synced_at: string | null;
  last_collected_at: string | null;
  last_error: string | null;
  observation_note: string;
};

export type CloudProviderTestResult = {
  provider: string;
  provider_id: string;
  status: string;
  reachable: boolean;
  endpoint: string;
  model_count: number | null;
  latency_ms: number | null;
  checked_at: string;
  error: string | null;
};

export type UnifiedProviderRow = {
  provider_id: number;
  provider: string;
  provider_type: string;
  input_tokens: number;
  output_tokens: number;
  cached_tokens: number;
  total_tokens: number;
  request_count: number;
  average_duration_ms: number | null;
  unknown_token_events: number;
  share: number;
  estimated_costs: { currency: string; amount: string }[];
};

export type UnifiedAnalytics = {
  overview: {
    total_tokens: number;
    input_tokens: number;
    output_tokens: number;
    cached_tokens: number;
    reasoning_tokens: number;
    total_requests: number;
    average_duration_ms: number | null;
    active_providers: number;
    unknown_token_events: number;
  };
  providers: UnifiedProviderRow[];
  models: ModelUsage[];
  daily: TimeBucket[];
  costs: {
    estimated_totals: { currency: string; amount: string }[];
    unpriced_events: number;
  };
};

export type CostAmount = { currency: string; amount: string };

export type AgentSummary = {
  id: number;
  name: string;
  agent_identifier: string;
  agent_type: string;
  provider: string | null;
  description: string | null;
  status: string;
  associated_models: string[];
  associated_projects: string[];
  first_seen_at: string | null;
  last_active_at: string | null;
  total_requests: number;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  estimated_costs: CostAmount[];
  unpriced_events: number;
};

export type ProjectSummary = {
  id: number | null;
  name: string;
  project_identifier: string;
  description: string | null;
  status: string;
  created_at: string | null;
  updated_at: string | null;
  associated_agents: string[];
  session_count: number;
  total_requests: number;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  active_duration_seconds: number;
  estimated_costs: CostAmount[];
  unpriced_events: number;
};

export type SessionSummary = {
  id: number;
  session_identifier: string;
  session_name: string | null;
  status: "active" | "paused" | "completed";
  project_id: number | null;
  project_name: string | null;
  agent_id: number | null;
  agent_name: string | null;
  provider_name: string | null;
  model_name: string | null;
  started_at: string;
  paused_at: string | null;
  ended_at: string | null;
  elapsed_duration_seconds: number;
  active_duration_seconds: number;
  total_requests: number;
  input_tokens: number;
  output_tokens: number;
  total_tokens: number;
  estimated_costs: CostAmount[];
  unpriced_events: number;
};

export type ActivityFeedItem = {
  id: number;
  event_type: string;
  description: string | null;
  occurred_at: string;
  duration_seconds: number | null;
  session_id: number | null;
  session_name: string | null;
  agent_id: number | null;
  agent_name: string | null;
  project_id: number | null;
  project_name: string | null;
  provider_id: number | null;
  provider_name: string | null;
};

export type TimeIntelligenceData = {
  summary: {
    session_count: number;
    total_elapsed_duration_seconds: number;
    total_observed_active_seconds: number;
    average_session_duration_seconds: number;
    average_active_duration_seconds: number;
    average_requests_per_session: number;
    tokens_per_session: number;
    tokens_per_active_hour: number | null;
    total_requests: number;
    total_tokens: number;
  };
  usage_by_hour: { hour: number; requests: number; tokens: number }[];
  usage_by_day: { date: string; requests: number; tokens: number; sessions: number; active_seconds: number }[];
  projects: ProjectSummary[];
  agents: AgentSummary[];
};

export type UniversalIntegration = {
  id: string;
  name: string;
  integration_type: string;
  status: string;
  capabilities: string[];
  events_collected: number;
  last_event_at: string | null;
  documentation_link: string;
  instructions: string;
};

export type ImportPreviewResponse = {
  format: "json" | "jsonl" | "csv";
  total_rows: number;
  valid_count: number;
  invalid_count: number;
  duplicate_count: number;
  invalid_rows: { row: number; reason: string }[];
  sample_events: {
    provider: string;
    model: string;
    input_tokens: number | null;
    output_tokens: number | null;
    total_tokens: number | null;
    started_at: string;
    accuracy_status: string;
  }[];
};

export type ImportCommitResponse = {
  format: "json" | "jsonl" | "csv";
  source_name: string | null;
  total_rows: number;
  valid_count: number;
  invalid_count: number;
  duplicate_count: number;
  imported_count: number;
  invalid_rows: { row: number; reason: string }[];
};

export type ImportHistoryItem = {
  id: number;
  occurred_at: string;
  description: string | null;
  format?: string;
  source_name?: string | null;
  imported_count?: number;
  duplicate_count?: number;
  invalid_count?: number;
};

export type AdvancedAnalyticsData = {
  range: { preset: string; start_at: string | null; end_at: string | null };
  summary: Overview & {
    average_tokens_per_request: number;
    verified_costs: CostAmount[];
    estimated_costs: CostAmount[];
    priced_events: number;
    unpriced_events: number;
    pricing_coverage_pct: number | null;
  };
  growth: {
    token_growth_pct: number | null;
    request_growth_pct: number | null;
    cost_growth_pct: number | null;
  };
  providers: ProviderUsage[];
  models: ModelUsage[];
  most_frequent_models: ModelUsage[];
  highest_cost_models: {
    model_id: number;
    model: string;
    provider: string;
    currency: string;
    total_cost: string;
    average_cost_per_request: string;
    request_count: number;
    total_tokens: number;
  }[];
  trends: {
    daily: TimeBucket[];
    weekly: TimeBucket[];
    monthly: TimeBucket[];
    hourly: { hour: number; requests: number; tokens: number }[];
    daily_costs: { period: string; currency: string; amount: string }[];
  };
};

export type BudgetItem = {
  id: number;
  name: string;
  amount: string;
  currency: string;
  period: "daily" | "weekly" | "monthly" | "custom";
  start_date: string | null;
  end_date: string | null;
  provider_name: string | null;
  project_name: string | null;
  model_name: string | null;
  agent_name: string | null;
  enabled: boolean;
  current_spending: string;
  remaining_budget: string;
  percentage_consumed: number;
  projected_spending: string | null;
  is_projection_estimated: boolean;
  total_events: number;
  priced_events: number;
  unpriced_events: number;
  incomplete_cost_coverage: boolean;
};

export type NotificationItem = {
  id: number;
  alert_type: string;
  severity: "info" | "warning" | "critical";
  title: string;
  message: string;
  is_read: boolean;
  is_dismissed: boolean;
  created_at: string;
};

export type UserPreferences = {
  general: {
    display_name: string;
    currency: string;
    timezone: string;
    date_format: string;
    number_format: string;
  };
  usage_pricing: {
    default_currency: string;
    cost_calculation_mode: string;
    unknown_pricing_display: string;
  };
  privacy: { retention_days: number };
  notifications: {
    budget_thresholds: number[];
    unusual_usage_alerts: boolean;
    provider_error_notifications: boolean;
    missing_pricing_alerts: boolean;
  };
  dashboard: {
    default_date_range: string;
    visible_widgets: string[];
    chart_presentation: string;
  };
};

const apiBase = (process.env.NEXT_PUBLIC_TOKENTRACK_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

export function dateRangeFor(period: string, now = new Date()): { start_at?: string; end_at?: string } {
  if (period === "All time") return {};
  const end = new Date(now);
  end.setUTCHours(23, 59, 59, 999);
  const start = new Date(now);
  start.setUTCHours(0, 0, 0, 0);
  const days = period === "Today" ? 1 : Number.parseInt(period, 10);
  if (Number.isFinite(days) && days > 1) start.setUTCDate(start.getUTCDate() - (days - 1));
  return { start_at: start.toISOString(), end_at: end.toISOString() };
}

async function getJson<T>(path: string, range: { start_at?: string; end_at?: string }): Promise<T> {
  const params = new URLSearchParams();
  if (range.start_at) params.set("start_at", range.start_at);
  if (range.end_at) params.set("end_at", range.end_at);
  const query = params.toString();
  const suffix = query ? `?${query}` : "";
  let response: Response;
  try {
    response = await fetch(`${apiBase}${path}${suffix}`, { cache: "no-store" });
  } catch {
    throw new Error("TokenTrack could not reach the local service. Check that the API is running.");
  }
  if (!response.ok) throw new Error(`The local service returned an error (${response.status}). Try again in a moment.`);
  return response.json() as Promise<T>;
}

export async function loadDashboard(period: string): Promise<DashboardData> {
  const range = dateRangeFor(period);
  const [overview, providers, models, daily] = await Promise.all([
    getJson<Overview>("/api/analytics/overview", range),
    getJson<ProviderUsage[]>("/api/analytics/providers", range),
    getJson<ModelUsage[]>("/api/analytics/models", range),
    getJson<TimeBucket[]>("/api/analytics/daily", range),
  ]);
  return { overview, providers, models, daily };
}

export function formatTokens(value: number): string {
  return new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 }).format(value);
}

export function formatDurationMs(value: number | null | undefined): string {
  if (value === null || value === undefined || !Number.isFinite(value)) return "—";
  if (value < 1000) return `${Math.round(value)} ms`;
  return `${(value / 1000).toFixed(2)} s`;
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${apiBase}${path}`, { cache: "no-store", ...init });
  } catch {
    throw new Error("TokenTrack could not reach the local service. Check that the API is running.");
  }
  if (!response.ok) throw new Error(`The local service returned an error (${response.status}). Try again in a moment.`);
  return response.json() as Promise<T>;
}

export async function loadOllamaStatus(refresh = false): Promise<OllamaStatus> {
  return requestJson<OllamaStatus>(`/api/ollama/status${refresh ? "?refresh=true" : ""}`);
}

export async function testOllamaConnection(): Promise<OllamaStatus> {
  return requestJson<OllamaStatus>("/api/ollama/test", { method: "POST" });
}

export async function syncOllamaModels(): Promise<OllamaSyncResult> {
  return requestJson<OllamaSyncResult>("/api/ollama/sync", { method: "POST" });
}

export async function loadOllamaDashboard(period: string): Promise<OllamaDashboardData> {
  const range = dateRangeFor(period);
  const params = new URLSearchParams();
  if (range.start_at) params.set("start_at", range.start_at);
  if (range.end_at) params.set("end_at", range.end_at);
  const suffix = params.toString() ? `?${params.toString()}` : "";
  const [status, usage, activity] = await Promise.all([
    loadOllamaStatus(false),
    requestJson<OllamaUsageResponse>(`/api/ollama/usage${suffix}`),
    requestJson<OllamaActivityResponse>("/api/ollama/activity?limit=15"),
  ]);
  return { status, usage, activity };
}

export async function loadCloudProviders(): Promise<CloudProviderSummary[]> {
  return requestJson<CloudProviderSummary[]>("/api/providers");
}

export async function configureCloudProvider(
  providerId: string,
  payload: { api_key?: string; base_url?: string; clear?: boolean }
): Promise<CloudProviderSummary> {
  return requestJson<CloudProviderSummary>(`/api/providers/${providerId}/configure`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function testCloudProvider(providerId: string): Promise<CloudProviderTestResult> {
  return requestJson<CloudProviderTestResult>(`/api/providers/${providerId}/test`, { method: "POST" });
}

export async function syncCloudProvider(providerId: string): Promise<{ models_discovered: number; error: string | null }> {
  return requestJson<{ models_discovered: number; error: string | null }>(`/api/providers/${providerId}/sync`, {
    method: "POST",
  });
}

export async function loadUnifiedAnalytics(period: string): Promise<UnifiedAnalytics> {
  const range = dateRangeFor(period);
  const params = new URLSearchParams();
  if (range.start_at) params.set("start_at", range.start_at);
  if (range.end_at) params.set("end_at", range.end_at);
  const suffix = params.toString() ? `?${params.toString()}` : "";
  return requestJson<UnifiedAnalytics>(`/api/analytics/unified${suffix}`);
}

export function formatSeconds(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined || !Number.isFinite(seconds)) return "—";
  const s = Math.max(0, Math.round(seconds));
  if (s < 60) return `${s}s`;
  const mins = Math.floor(s / 60);
  const rem = s % 60;
  if (mins < 60) return `${mins}m ${rem}s`;
  const hrs = Math.floor(mins / 60);
  return `${hrs}h ${mins % 60}m`;
}

export function formatCosts(costs: CostAmount[]): string {
  if (!costs.length) return "Unpriced";
  return costs.map((c) => `${c.currency} ${c.amount}`).join(" · ");
}

export async function loadAgents(): Promise<AgentSummary[]> {
  return requestJson<AgentSummary[]>("/api/agents");
}

export async function createAgent(payload: {
  name: string;
  agent_type: string;
  provider?: string;
  description?: string;
}): Promise<AgentSummary> {
  return requestJson<AgentSummary>("/api/agents", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function loadProjects(): Promise<ProjectSummary[]> {
  return requestJson<ProjectSummary[]>("/api/projects");
}

export async function createProject(payload: { name: string; description?: string }): Promise<ProjectSummary> {
  return requestJson<ProjectSummary>("/api/projects", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function updateProjectStatus(projectId: number, status: "active" | "archived"): Promise<ProjectSummary> {
  return requestJson<ProjectSummary>(`/api/projects/${projectId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ status }),
  });
}

export async function loadSessions(limit = 50): Promise<{ items: SessionSummary[]; total: number }> {
  return requestJson<{ items: SessionSummary[]; total: number }>(`/api/sessions?limit=${limit}`);
}

export async function startSession(payload: {
  session_name?: string;
  project_id?: number;
  agent_id?: number;
}): Promise<SessionSummary> {
  return requestJson<SessionSummary>("/api/sessions/start", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function pauseSession(sessionId: number): Promise<SessionSummary> {
  return requestJson<SessionSummary>(`/api/sessions/${sessionId}/pause`, { method: "POST" });
}

export async function resumeSession(sessionId: number): Promise<SessionSummary> {
  return requestJson<SessionSummary>(`/api/sessions/${sessionId}/resume`, { method: "POST" });
}

export async function endSession(sessionId: number): Promise<SessionSummary> {
  return requestJson<SessionSummary>(`/api/sessions/${sessionId}/end`, { method: "POST" });
}

export async function loadActivities(filters?: { event_type?: string; limit?: number }): Promise<{ items: ActivityFeedItem[]; total: number }> {
  const params = new URLSearchParams();
  if (filters?.event_type) params.set("event_type", filters.event_type);
  params.set("limit", String(filters?.limit ?? 40));
  return requestJson<{ items: ActivityFeedItem[]; total: number }>(`/api/activity?${params.toString()}`);
}

export async function loadTimeIntelligence(period: string): Promise<TimeIntelligenceData> {
  const range = dateRangeFor(period);
  const params = new URLSearchParams();
  if (range.start_at) params.set("start_at", range.start_at);
  if (range.end_at) params.set("end_at", range.end_at);
  const suffix = params.toString() ? `?${params.toString()}` : "";
  return requestJson<TimeIntelligenceData>(`/api/analytics/time${suffix}`);
}

export async function loadUniversalIntegrations(): Promise<UniversalIntegration[]> {
  return requestJson<UniversalIntegration[]>("/api/integrations");
}

export async function previewUsageImport(payload: {
  format: "json" | "jsonl" | "csv";
  content: string;
  source_name?: string;
}): Promise<ImportPreviewResponse> {
  return requestJson<ImportPreviewResponse>("/api/imports/preview", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function commitUsageImport(payload: {
  format: "json" | "jsonl" | "csv";
  content: string;
  source_name?: string;
}): Promise<ImportCommitResponse> {
  return requestJson<ImportCommitResponse>("/api/imports/commit", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function loadImportHistory(): Promise<ImportHistoryItem[]> {
  return requestJson<ImportHistoryItem[]>("/api/imports/history");
}

export async function loadAdvancedAnalytics(params: {
  preset?: string;
  start_at?: string;
  end_at?: string;
}): Promise<AdvancedAnalyticsData> {
  const qs = new URLSearchParams();
  if (params.preset) qs.set("preset", params.preset);
  if (params.start_at) qs.set("start_at", params.start_at);
  if (params.end_at) qs.set("end_at", params.end_at);
  const suffix = qs.toString() ? `?${qs.toString()}` : "";
  return requestJson<AdvancedAnalyticsData>(`/api/analytics/advanced${suffix}`);
}

export async function loadBudgets(): Promise<BudgetItem[]> {
  return requestJson<BudgetItem[]>("/api/budgets");
}

export async function createBudget(payload: {
  name: string;
  amount: number;
  currency: string;
  period: "daily" | "weekly" | "monthly" | "custom";
}): Promise<BudgetItem> {
  return requestJson<BudgetItem>("/api/budgets", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function toggleBudget(budgetId: number, enabled: boolean): Promise<BudgetItem> {
  return requestJson<BudgetItem>(`/api/budgets/${budgetId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ enabled }),
  });
}

export async function deleteBudget(budgetId: number): Promise<void> {
  await requestJson(`/api/budgets/${budgetId}`, { method: "DELETE" });
}

export async function loadNotifications(evaluate = true): Promise<{ items: NotificationItem[]; unread_count: number }> {
  return requestJson<{ items: NotificationItem[]; unread_count: number }>(`/api/notifications?evaluate=${evaluate}`);
}

export async function updateNotification(
  id: number,
  payload: { is_read?: boolean; is_dismissed?: boolean }
): Promise<NotificationItem> {
  return requestJson<NotificationItem>(`/api/notifications/${id}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export function buildExportUrl(params: {
  dataset: string;
  format: "csv" | "json";
  provider?: string;
  accuracy_status?: string;
}): string {
  const qs = new URLSearchParams({ format: params.format });
  if (params.provider) qs.set("provider", params.provider);
  if (params.accuracy_status) qs.set("accuracy_status", params.accuracy_status);
  return `${apiBase}/api/exports/${params.dataset}?${qs.toString()}`;
}

export async function loadSettings(): Promise<UserPreferences> {
  return requestJson<UserPreferences>("/api/settings");
}

export async function updateSettings(payload: Partial<UserPreferences>): Promise<UserPreferences> {
  return requestJson<UserPreferences>("/api/settings", {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function clearUsageData(confirm: boolean): Promise<{ usage_events_deleted: number; activity_events_deleted: number }> {
  return requestJson<{ usage_events_deleted: number; activity_events_deleted: number }>("/api/settings/clear-usage", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ confirm }),
  });
}
