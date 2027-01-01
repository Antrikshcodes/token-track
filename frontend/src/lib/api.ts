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
