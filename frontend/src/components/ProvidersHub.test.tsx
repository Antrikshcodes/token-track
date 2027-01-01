import { createElement } from "react";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { ProvidersHub } from "./ProvidersHub";
import {
  configureCloudProvider,
  loadCloudProviders,
  loadUnifiedAnalytics,
  testCloudProvider,
} from "@/lib/api";

vi.mock("@/lib/api", () => ({
  loadCloudProviders: vi.fn(),
  configureCloudProvider: vi.fn(),
  testCloudProvider: vi.fn(),
  syncCloudProvider: vi.fn(),
  loadUnifiedAnalytics: vi.fn(),
  loadOllamaDashboard: vi.fn().mockResolvedValue({
    status: {
      status: "disconnected",
      endpoint: "http://127.0.0.1:11434",
      reachable: false,
      version: null,
      installed_model_count: 0,
      last_checked_at: null,
      last_synced_at: null,
      last_error: null,
      collection_scope: "instrumented_local_requests",
      observation_note: "Local only.",
    },
    usage: {
      overview: {
        total_input_tokens: 0,
        total_output_tokens: 0,
        total_tokens: 0,
        total_requests: 0,
        average_inference_duration_ms: null,
        verified_requests: 0,
        partial_or_unavailable_requests: 0,
      },
      models: [],
    },
    activity: { items: [], total: 0, limit: 15, offset: 0 },
  }),
  testOllamaConnection: vi.fn(),
  syncOllamaModels: vi.fn(),
  formatTokens: (value: number) => new Intl.NumberFormat("en-US").format(value),
  formatDurationMs: (value: number | null | undefined) => (value == null ? "—" : `${Math.round(value)} ms`),
}));

const loadProvidersMock = vi.mocked(loadCloudProviders);
const loadUnifiedMock = vi.mocked(loadUnifiedAnalytics);
const configureMock = vi.mocked(configureCloudProvider);
const testMock = vi.mocked(testCloudProvider);

const sampleProviders = [
  {
    provider_id: "openai",
    display_name: "OpenAI",
    provider_type: "cloud",
    endpoint: "https://api.openai.com/v1",
    status: "connected",
    configured: true,
    masked_key: "sk-p••••••••1234",
    credential_source: "local_store" as const,
    model_count: 12,
    request_count: 4,
    total_tokens: 1200,
    last_checked_at: "2026-06-01T10:00:00Z",
    last_synced_at: "2026-06-01T10:00:00Z",
    last_collected_at: "2026-06-01T10:05:00Z",
    last_error: null,
    observation_note: "Instrumented only.",
  },
  {
    provider_id: "anthropic",
    display_name: "Anthropic",
    provider_type: "cloud",
    endpoint: "https://api.anthropic.com/v1",
    status: "disconnected",
    configured: false,
    masked_key: null,
    credential_source: "none" as const,
    model_count: 0,
    request_count: 0,
    total_tokens: 0,
    last_checked_at: null,
    last_synced_at: null,
    last_collected_at: null,
    last_error: null,
    observation_note: "Instrumented only.",
  },
];

const sampleUnified = {
  overview: {
    total_tokens: 1200,
    input_tokens: 800,
    output_tokens: 400,
    cached_tokens: 100,
    reasoning_tokens: 0,
    total_requests: 4,
    average_duration_ms: 640,
    active_providers: 1,
    unknown_token_events: 0,
  },
  providers: [
    {
      provider_id: 1,
      provider: "OpenAI",
      provider_type: "cloud",
      input_tokens: 800,
      output_tokens: 400,
      cached_tokens: 100,
      total_tokens: 1200,
      request_count: 4,
      average_duration_ms: 640,
      unknown_token_events: 0,
      share: 1,
      estimated_costs: [{ currency: "USD", amount: "0.006" }],
    },
  ],
  models: [],
  daily: [],
  costs: { estimated_totals: [{ currency: "USD", amount: "0.006" }], unpriced_events: 0 },
};

beforeEach(() => {
  loadProvidersMock.mockReset();
  loadUnifiedMock.mockReset();
  configureMock.mockReset();
  testMock.mockReset();
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("ProvidersHub", () => {
  it("renders unified analytics and masked cloud provider credentials", async () => {
    loadProvidersMock.mockResolvedValue(sampleProviders);
    loadUnifiedMock.mockResolvedValue(sampleUnified);

    render(createElement(ProvidersHub, { period: "7 days" }));

    expect(await screen.findByText("Unified Multi-Provider Analytics")).toBeTruthy();
    expect(screen.getByText("Key: sk-p••••••••1234 (local_store)")).toBeTruthy();
    expect(screen.getByText("No API key configured")).toBeTruthy();
    expect(screen.getByText("USD 0.006")).toBeTruthy();
  });

  it("allows saving a masked API key and testing connection", async () => {
    loadProvidersMock.mockResolvedValue(sampleProviders);
    loadUnifiedMock.mockResolvedValue(sampleUnified);
    configureMock.mockResolvedValue(sampleProviders[0]);
    testMock.mockResolvedValue({
      provider: "OpenAI",
      provider_id: "openai",
      status: "connected",
      reachable: true,
      endpoint: "https://api.openai.com/v1",
      model_count: 12,
      latency_ms: 110,
      checked_at: "2026-06-01T10:10:00Z",
      error: null,
    });

    render(createElement(ProvidersHub, { period: "7 days" }));
    await screen.findByText("Unified Multi-Provider Analytics");

    fireEvent.click(screen.getByRole("button", { name: "Add key" }));
    const input = screen.getByLabelText("Anthropic API key");
    fireEvent.change(input, { target: { value: "sk-ant-new-secret-key" } });
    fireEvent.click(screen.getByRole("button", { name: "Save" }));
    await waitFor(() => expect(configureMock).toHaveBeenCalledWith("anthropic", { api_key: "sk-ant-new-secret-key" }));

    const testButtons = screen.getAllByRole("button", { name: "Test connection" });
    fireEvent.click(testButtons[0]);
    await waitFor(() => expect(testMock).toHaveBeenCalledWith("openai"));
  });

  it("shows API error state when loading fails", async () => {
    loadProvidersMock.mockRejectedValue(new Error("Backend unreachable"));
    loadUnifiedMock.mockResolvedValue(sampleUnified);

    render(createElement(ProvidersHub, { period: "7 days" }));
    expect(await screen.findByRole("alert")).toBeTruthy();
    expect(screen.getByText("Backend unreachable")).toBeTruthy();
  });
});
