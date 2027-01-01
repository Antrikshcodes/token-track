import { createElement } from "react";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  AnalyticsView,
  BudgetsView,
  NotificationsView,
  ReportsExportView,
  SettingsView,
} from "./Phase7Views";
import {
  createBudget,
  loadAdvancedAnalytics,
  loadBudgets,
  loadNotifications,
  loadSettings,
  updateNotification,
  updateSettings,
} from "@/lib/api";

vi.mock("@/lib/api", () => ({
  loadAdvancedAnalytics: vi.fn(),
  loadBudgets: vi.fn(),
  createBudget: vi.fn(),
  toggleBudget: vi.fn(),
  deleteBudget: vi.fn(),
  loadNotifications: vi.fn(),
  updateNotification: vi.fn(),
  buildExportUrl: vi.fn().mockReturnValue("/api/exports/usage_events?format=csv"),
  loadSettings: vi.fn(),
  updateSettings: vi.fn(),
  clearUsageData: vi.fn(),
  formatTokens: (v: number) => new Intl.NumberFormat("en-US").format(v),
  formatCosts: (c: { currency: string; amount: string }[]) => (c.length ? `${c[0].currency} ${c[0].amount}` : "Unpriced"),
}));

const loadAdvMock = vi.mocked(loadAdvancedAnalytics);
const loadBudgetsMock = vi.mocked(loadBudgets);
const createBudgetMock = vi.mocked(createBudget);
const loadNotifsMock = vi.mocked(loadNotifications);
const updateNotifMock = vi.mocked(updateNotification);
const loadSettingsMock = vi.mocked(loadSettings);
const updateSettingsMock = vi.mocked(updateSettings);

beforeEach(() => vi.clearAllMocks());
afterEach(() => cleanup());

describe("Phase 7 Frontend Views", () => {
  it("renders AnalyticsView with verified vs estimated cost", async () => {
    loadAdvMock.mockResolvedValue({
      range: { preset: "7d", start_at: null, end_at: null },
      summary: {
        total_tokens: 1500,
        input_tokens: 1000,
        output_tokens: 500,
        event_count: 3,
        session_count: 1,
        inference_duration_ms: 800,
        known_token_events: 3,
        unknown_token_events: 0,
        average_tokens_per_request: 500,
        verified_costs: [{ currency: "USD", amount: "0.02" }],
        estimated_costs: [],
        priced_events: 3,
        unpriced_events: 0,
        pricing_coverage_pct: 100,
      },
      growth: { token_growth_pct: 15, request_growth_pct: 10, cost_growth_pct: 5 },
      providers: [],
      models: [],
      most_frequent_models: [],
      highest_cost_models: [],
      trends: { daily: [], weekly: [], monthly: [], hourly: [], daily_costs: [] },
    });

    render(createElement(AnalyticsView));
    expect(await screen.findByText("USD 0.02")).toBeTruthy();
    expect(screen.getByText("Pricing coverage: 100%")).toBeTruthy();
  });

  it("renders BudgetsView and creates a budget", async () => {
    loadBudgetsMock.mockResolvedValue([
      {
        id: 1,
        name: "Monthly Cap",
        amount: "50",
        currency: "USD",
        period: "monthly",
        start_date: null,
        end_date: null,
        provider_name: null,
        project_name: null,
        model_name: null,
        agent_name: null,
        enabled: true,
        current_spending: "10",
        remaining_budget: "40",
        percentage_consumed: 20,
        projected_spending: "25",
        is_projection_estimated: true,
        total_events: 2,
        priced_events: 2,
        unpriced_events: 0,
        incomplete_cost_coverage: false,
      },
    ]);
    createBudgetMock.mockResolvedValue({} as never);

    render(createElement(BudgetsView));
    expect(await screen.findByText("Monthly Cap")).toBeTruthy();
    expect(screen.getByText("20%")).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "New budget" }));
    fireEvent.change(screen.getByPlaceholderText("Budget name (e.g. Monthly Cloud Cap)"), { target: { value: "Weekly Cap" } });
    fireEvent.click(screen.getByRole("button", { name: "Create budget" }));
    await waitFor(() => expect(createBudgetMock).toHaveBeenCalled());
  });

  it("renders NotificationsView and marks notification read", async () => {
    loadNotifsMock.mockResolvedValue({
      items: [
        {
          id: 5,
          alert_type: "budget_75",
          severity: "warning",
          title: "Budget reached 75%",
          message: "Spent 7.50 USD of 10.00 USD",
          is_read: false,
          is_dismissed: false,
          created_at: "2026-06-15T10:00:00Z",
        },
      ],
      unread_count: 1,
    });
    updateNotifMock.mockResolvedValue({} as never);

    render(createElement(NotificationsView));
    expect(await screen.findByText("Budget reached 75%")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Mark read" }));
    await waitFor(() => expect(updateNotifMock).toHaveBeenCalledWith(5, { is_read: true }));
  });

  it("renders ReportsExportView and SettingsView", async () => {
    render(createElement(ReportsExportView));
    expect(screen.getByText("Download CSV")).toBeTruthy();

    loadSettingsMock.mockResolvedValue({
      general: { display_name: "Local workspace", currency: "USD", timezone: "UTC", date_format: "YYYY-MM-DD", number_format: "en-US" },
      usage_pricing: { default_currency: "USD", cost_calculation_mode: "explicit_rates_only", unknown_pricing_display: "show_unpriced" },
      privacy: { retention_days: 0 },
      notifications: { budget_thresholds: [50, 75, 90, 100], unusual_usage_alerts: true, provider_error_notifications: true, missing_pricing_alerts: true },
      dashboard: { default_date_range: "7 days", visible_widgets: [], chart_presentation: "area" },
    });
    updateSettingsMock.mockResolvedValue({
      general: { display_name: "Updated", currency: "USD", timezone: "UTC", date_format: "YYYY-MM-DD", number_format: "en-US" },
      usage_pricing: { default_currency: "USD", cost_calculation_mode: "explicit_rates_only", unknown_pricing_display: "show_unpriced" },
      privacy: { retention_days: 0 },
      notifications: { budget_thresholds: [50, 75, 90, 100], unusual_usage_alerts: true, provider_error_notifications: true, missing_pricing_alerts: true },
      dashboard: { default_date_range: "7 days", visible_widgets: [], chart_presentation: "area" },
    });

    render(createElement(SettingsView));
    expect(await screen.findByLabelText("Display name")).toBeTruthy();
    fireEvent.click(screen.getByRole("button", { name: "Save preferences" }));
    await waitFor(() => expect(updateSettingsMock).toHaveBeenCalled());
  });
});
