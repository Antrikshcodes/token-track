import { createElement } from "react";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { AgentsView, ProjectsView, SessionsView, TimeAndActivityView } from "./ProductivityViews";
import {
  endSession,
  loadActivities,
  loadAgents,
  loadProjects,
  loadSessions,
  loadTimeIntelligence,
  startSession,
} from "@/lib/api";

vi.mock("@/lib/api", () => ({
  loadAgents: vi.fn(),
  createAgent: vi.fn(),
  loadProjects: vi.fn(),
  createProject: vi.fn(),
  updateProjectStatus: vi.fn(),
  loadSessions: vi.fn(),
  startSession: vi.fn(),
  pauseSession: vi.fn(),
  resumeSession: vi.fn(),
  endSession: vi.fn(),
  loadActivities: vi.fn(),
  loadTimeIntelligence: vi.fn(),
  formatTokens: (v: number) => new Intl.NumberFormat("en-US").format(v),
  formatSeconds: (s: number | null | undefined) => (s == null ? "—" : `${s}s`),
  formatCosts: (c: { currency: string; amount: string }[]) => (c.length ? `${c[0].currency} ${c[0].amount}` : "Unpriced"),
}));

const loadAgentsMock = vi.mocked(loadAgents);
const loadProjectsMock = vi.mocked(loadProjects);
const loadSessionsMock = vi.mocked(loadSessions);
const startSessionMock = vi.mocked(startSession);
const endSessionMock = vi.mocked(endSession);
const loadActivitiesMock = vi.mocked(loadActivities);
const loadTimeMock = vi.mocked(loadTimeIntelligence);

beforeEach(() => {
  vi.clearAllMocks();
});

afterEach(() => {
  cleanup();
});

describe("Phase 5 Productivity Views", () => {
  it("renders AgentsView with registered agent stats", async () => {
    loadAgentsMock.mockResolvedValue([
      {
        id: 1,
        name: "Claude Code",
        agent_identifier: "claude-code",
        agent_type: "coding",
        provider: "Anthropic",
        description: "CLI agent",
        status: "available",
        associated_models: ["claude-sonnet-4"],
        associated_projects: ["TokenTrack"],
        first_seen_at: "2026-06-10T10:00:00Z",
        last_active_at: "2026-06-10T10:30:00Z",
        total_requests: 5,
        input_tokens: 1000,
        output_tokens: 500,
        total_tokens: 1500,
        estimated_costs: [{ currency: "USD", amount: "0.01" }],
        unpriced_events: 0,
      },
    ]);
    render(createElement(AgentsView));
    expect(await screen.findByText("Claude Code")).toBeTruthy();
    expect(screen.getByText("1,500")).toBeTruthy();
  });

  it("renders ProjectsView with project metrics", async () => {
    loadProjectsMock.mockResolvedValue([
      {
        id: 1,
        name: "TokenTrack Core",
        project_identifier: "tokentrack-core",
        description: "Main codebase",
        status: "active",
        created_at: "2026-06-10T10:00:00Z",
        updated_at: "2026-06-10T10:00:00Z",
        associated_agents: ["Claude Code"],
        session_count: 2,
        total_requests: 8,
        input_tokens: 2000,
        output_tokens: 1000,
        total_tokens: 3000,
        active_duration_seconds: 900,
        estimated_costs: [],
        unpriced_events: 8,
      },
    ]);
    render(createElement(ProjectsView));
    expect(await screen.findByText("TokenTrack Core")).toBeTruthy();
    expect(screen.getByText("900s")).toBeTruthy();
  });

  it("renders SessionsView and triggers start and end actions", async () => {
    loadProjectsMock.mockResolvedValue([]);
    loadAgentsMock.mockResolvedValue([]);
    loadSessionsMock.mockResolvedValue({
      items: [
        {
          id: 10,
          session_identifier: "sess_abc",
          session_name: "Debug Session",
          status: "active",
          project_id: null,
          project_name: null,
          agent_id: null,
          agent_name: null,
          provider_name: null,
          model_name: null,
          started_at: "2026-06-10T10:00:00Z",
          paused_at: null,
          ended_at: null,
          elapsed_duration_seconds: 120,
          active_duration_seconds: 120,
          total_requests: 1,
          input_tokens: 100,
          output_tokens: 50,
          total_tokens: 150,
          estimated_costs: [],
          unpriced_events: 1,
        },
      ],
      total: 1,
    });
    startSessionMock.mockResolvedValue({} as never);
    endSessionMock.mockResolvedValue({} as never);

    render(createElement(SessionsView));
    expect(await screen.findByText("Debug Session")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "End Debug Session" }));
    await waitFor(() => expect(endSessionMock).toHaveBeenCalledWith(10));

    fireEvent.click(screen.getByRole("button", { name: "Start session" }));
    await waitFor(() => expect(startSessionMock).toHaveBeenCalled());
  });

  it("renders TimeAndActivityView with timeline items", async () => {
    loadTimeMock.mockResolvedValue({
      summary: {
        session_count: 2,
        total_elapsed_duration_seconds: 1800,
        total_observed_active_seconds: 1500,
        average_session_duration_seconds: 900,
        average_active_duration_seconds: 750,
        average_requests_per_session: 3,
        tokens_per_session: 600,
        tokens_per_active_hour: 2880,
        total_requests: 6,
        total_tokens: 1200,
      },
      usage_by_hour: [],
      usage_by_day: [],
      projects: [],
      agents: [],
    });
    loadActivitiesMock.mockResolvedValue({
      items: [
        {
          id: 1,
          event_type: "session_started",
          description: "Started session 'Morning Sprint'",
          occurred_at: "2026-06-10T09:00:00Z",
          duration_seconds: null,
          session_id: 1,
          session_name: "Morning Sprint",
          agent_id: null,
          agent_name: null,
          project_id: null,
          project_name: null,
          provider_id: null,
          provider_name: null,
        },
      ],
      total: 1,
    });

    render(createElement(TimeAndActivityView, { period: "7 days" }));
    expect(await screen.findByText("Started session 'Morning Sprint'")).toBeTruthy();
    expect(screen.getByText("1500s")).toBeTruthy();
  });
});
