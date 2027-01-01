import { createElement } from "react";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import Home from "./page";
import { loadDashboard, type DashboardData } from "@/lib/api";

vi.mock("@/lib/api", () => ({
  loadDashboard: vi.fn(),
  loadOllamaStatus: vi.fn().mockResolvedValue({
    status: "disconnected",
    endpoint: "http://127.0.0.1:11434",
    reachable: false,
    version: null,
    installed_model_count: 0,
    last_checked_at: null,
    last_synced_at: null,
    last_error: null,
    collection_scope: "instrumented_local_requests",
    observation_note: "",
  }),
  loadOllamaDashboard: vi.fn(),
  testOllamaConnection: vi.fn(),
  syncOllamaModels: vi.fn(),
  loadCloudProviders: vi.fn().mockResolvedValue([]),
  configureCloudProvider: vi.fn(),
  testCloudProvider: vi.fn(),
  syncCloudProvider: vi.fn(),
  loadUnifiedAnalytics: vi.fn(),
  loadAgents: vi.fn().mockResolvedValue([]),
  createAgent: vi.fn(),
  loadProjects: vi.fn().mockResolvedValue([]),
  createProject: vi.fn(),
  updateProjectStatus: vi.fn(),
  loadSessions: vi.fn().mockResolvedValue({ items: [], total: 0 }),
  startSession: vi.fn(),
  pauseSession: vi.fn(),
  resumeSession: vi.fn(),
  endSession: vi.fn(),
  loadActivities: vi.fn().mockResolvedValue({ items: [], total: 0 }),
  loadTimeIntelligence: vi.fn(),
  loadUniversalIntegrations: vi.fn().mockResolvedValue([]),
  previewUsageImport: vi.fn(),
  commitUsageImport: vi.fn(),
  loadImportHistory: vi.fn().mockResolvedValue([]),
  loadAdvancedAnalytics: vi.fn(),
  loadBudgets: vi.fn().mockResolvedValue([]),
  createBudget: vi.fn(),
  toggleBudget: vi.fn(),
  deleteBudget: vi.fn(),
  loadNotifications: vi.fn().mockResolvedValue({ items: [], unread_count: 0 }),
  updateNotification: vi.fn(),
  buildExportUrl: vi.fn().mockReturnValue("/api/exports/usage_events?format=csv"),
  loadSettings: vi.fn(),
  updateSettings: vi.fn(),
  clearUsageData: vi.fn(),
  formatTokens: (value: number) => new Intl.NumberFormat("en-US").format(value),
  formatDurationMs: (value: number | null | undefined) => (value == null ? "—" : `${Math.round(value)} ms`),
}));
vi.mock("recharts", () => {
  const Empty = () => null;
  return { Area: Empty, AreaChart: Empty, CartesianGrid: Empty, Cell: Empty, Pie: Empty, PieChart: Empty, ResponsiveContainer: Empty, Tooltip: Empty, XAxis: Empty, YAxis: Empty };
});

const overview = { total_tokens: 350, input_tokens: 200, output_tokens: 150, event_count: 2, session_count: 1, inference_duration_ms: 1250, known_token_events: 2, unknown_token_events: 0 };
const empty: DashboardData = { overview: { total_tokens: 0, input_tokens: 0, output_tokens: 0, event_count: 0, session_count: 0, inference_duration_ms: 0, known_token_events: 0, unknown_token_events: 0 }, providers: [], models: [], daily: [] };
const populated: DashboardData = {
  overview,
  providers: [{ provider_id: 1, provider: "Ollama", total_tokens: 350, event_count: 2, unknown_token_events: 0, share: 1 }],
  models: [{ model_id: 1, model: "qwen-local", provider: "Ollama", total_tokens: 350, event_count: 2, average_tokens_per_request: 175, unknown_token_events: 0 }],
  daily: [],
};

const loadMock = vi.mocked(loadDashboard);

beforeEach(() => { loadMock.mockReset(); });
afterEach(() => { cleanup(); vi.clearAllMocks(); });

describe("overview dashboard", () => {
  it("shows a loading state while the local API is pending", () => {
    loadMock.mockReturnValue(new Promise(() => undefined));
    render(createElement(Home));
    expect(screen.getByText("Loading local data")).toBeTruthy();
  });

  it("shows an honest empty state when the database has no events", async () => {
    loadMock.mockResolvedValue(empty);
    render(createElement(Home));
    expect(await screen.findByText("Your activity will appear here")).toBeTruthy();
    expect(screen.getByText("No usage recorded")).toBeTruthy();
    expect(screen.getByText("0 EVENTS")).toBeTruthy();
  });

  it("renders persisted model and provider analytics", async () => {
    loadMock.mockResolvedValue(populated);
    render(createElement(Home));
    expect(await screen.findByText("qwen-local")).toBeTruthy();
    expect(screen.getAllByText(/Ollama/)).toHaveLength(2);
    expect(screen.getByText("2 tracked requests")).toBeTruthy();
  });

  it("shows a safe API error and retries when requested", async () => {
    loadMock.mockRejectedValue(new Error("Local service is offline"));
    render(createElement(Home));
    expect(await screen.findByRole("alert")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Retry" }));
    await waitFor(() => expect(loadMock).toHaveBeenCalledTimes(2));
  });

  it("reloads usage after a date period is selected", async () => {
    loadMock.mockResolvedValue(empty);
    render(createElement(Home));
    await screen.findByText("Your activity will appear here");
    fireEvent.click(screen.getByRole("button", { name: "30 days" }));
    await waitFor(() => expect(loadMock).toHaveBeenLastCalledWith("30 days"));
  });

  it("navigates across Phase 3-7 views cleanly", async () => {
    loadMock.mockResolvedValue(empty);
    render(createElement(Home));
    await screen.findByText("Your activity will appear here");

    fireEvent.click(screen.getByRole("button", { name: "Reports" }));
    expect(await screen.findByText("Reports & Data Export")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Notifications" }));
    expect(await screen.findByText("Evaluate & refresh")).toBeTruthy();
  });
});
