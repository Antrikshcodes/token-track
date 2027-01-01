import { createElement } from "react";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { OllamaPanel } from "./OllamaPanel";
import {
  loadOllamaDashboard,
  syncOllamaModels,
  testOllamaConnection,
  type OllamaDashboardData,
} from "@/lib/api";

vi.mock("@/lib/api", () => ({
  loadOllamaDashboard: vi.fn(),
  testOllamaConnection: vi.fn(),
  syncOllamaModels: vi.fn(),
  formatTokens: (value: number) => new Intl.NumberFormat("en-US").format(value),
  formatDurationMs: (value: number | null | undefined) => (value == null ? "—" : `${Math.round(value)} ms`),
}));

const loadMock = vi.mocked(loadOllamaDashboard);
const testMock = vi.mocked(testOllamaConnection);
const syncMock = vi.mocked(syncOllamaModels);

const baseDisconnected: OllamaDashboardData = {
  status: {
    status: "disconnected",
    endpoint: "http://127.0.0.1:11434",
    reachable: false,
    version: null,
    installed_model_count: 0,
    last_checked_at: "2026-05-01T10:00:00Z",
    last_synced_at: null,
    last_error: "Ollama is not reachable at http://127.0.0.1:11434.",
    collection_scope: "instrumented_local_requests",
    observation_note: "Instrumented local requests only.",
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
};

beforeEach(() => {
  loadMock.mockReset();
  testMock.mockReset();
  syncMock.mockReset();
});

afterEach(() => {
  cleanup();
  vi.clearAllMocks();
});

describe("OllamaPanel", () => {
  it("renders loading state while fetching", () => {
    loadMock.mockReturnValue(new Promise(() => undefined));
    render(createElement(OllamaPanel, { period: "7 days" }));
    expect(screen.getByText("Loading Ollama models…")).toBeTruthy();
  });

  it("renders disconnected and no-usage states", async () => {
    loadMock.mockResolvedValue(baseDisconnected);
    render(createElement(OllamaPanel, { period: "7 days" }));
    expect(await screen.findByText("Disconnected")).toBeTruthy();
    expect(screen.getByText("No usage recorded")).toBeTruthy();
    expect(screen.getByText(/Ollama is not reachable/)).toBeTruthy();
  });

  it("renders connected state with no models installed", async () => {
    loadMock.mockResolvedValue({
      ...baseDisconnected,
      status: { ...baseDisconnected.status, status: "connected", reachable: true, last_error: null, version: "0.6.5" },
    });
    render(createElement(OllamaPanel, { period: "7 days" }));
    expect(await screen.findByText("Connected")).toBeTruthy();
    expect(screen.getByText(/No models installed in Ollama yet/)).toBeTruthy();
  });

  it("renders populated model analytics and partial telemetry activity", async () => {
    loadMock.mockResolvedValue({
      status: {
        ...baseDisconnected.status,
        status: "connected",
        reachable: true,
        installed_model_count: 1,
        last_error: null,
        last_synced_at: "2026-05-01T10:05:00Z",
      },
      usage: {
        overview: {
          total_input_tokens: 120,
          total_output_tokens: 80,
          total_tokens: 200,
          total_requests: 2,
          average_inference_duration_ms: 850,
          verified_requests: 1,
          partial_or_unavailable_requests: 1,
        },
        models: [
          {
            model_id: 1,
            model_name: "qwen2.5:7b",
            model_identifier: "qwen2.5:7b",
            family: "qwen2",
            parameter_size: "7.6B",
            quantization_level: "Q4_K_M",
            is_installed: true,
            input_tokens: 120,
            output_tokens: 80,
            total_tokens: 200,
            request_count: 2,
            average_inference_duration_ms: 850,
            unknown_token_events: 1,
          },
        ],
      },
      activity: {
        items: [
          {
            id: 1,
            event_id: "req-1",
            model: "qwen2.5:7b",
            input_tokens: 120,
            output_tokens: 80,
            total_tokens: 200,
            inference_duration_ms: 850,
            started_at: "2026-05-01T10:05:00Z",
            completed_at: "2026-05-01T10:05:01Z",
            tracking_source: "ollama_api",
            accuracy_status: "verified",
            partial_telemetry: false,
            stream: true,
            endpoint: "/api/chat",
            error: null,
          },
          {
            id: 2,
            event_id: "req-2",
            model: "qwen2.5:7b",
            input_tokens: null,
            output_tokens: null,
            total_tokens: null,
            inference_duration_ms: null,
            started_at: "2026-05-01T10:06:00Z",
            completed_at: null,
            tracking_source: "ollama_api",
            accuracy_status: "unavailable",
            partial_telemetry: true,
            stream: true,
            endpoint: "/api/generate",
            error: "Interrupted",
          },
        ],
        total: 2,
        limit: 15,
        offset: 0,
      },
    });
    render(createElement(OllamaPanel, { period: "7 days" }));
    expect(await screen.findByText("verified")).toBeTruthy();
    expect(screen.getByText("partial")).toBeTruthy();
    expect(screen.getByText("1 partial / unavailable")).toBeTruthy();
  });

  it("handles API error and reconnect action", async () => {
    loadMock.mockRejectedValueOnce(new Error("API offline"));
    render(createElement(OllamaPanel, { period: "7 days" }));
    expect(await screen.findByRole("alert")).toBeTruthy();
    loadMock.mockResolvedValueOnce(baseDisconnected);
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(loadMock).toHaveBeenCalledTimes(2));
  });
});
