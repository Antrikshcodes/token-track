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
