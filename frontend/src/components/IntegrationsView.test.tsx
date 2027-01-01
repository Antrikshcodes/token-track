import { createElement } from "react";
import { cleanup, fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { IntegrationsView } from "./IntegrationsView";
import {
  commitUsageImport,
  loadImportHistory,
  loadUniversalIntegrations,
  previewUsageImport,
} from "@/lib/api";

vi.mock("@/lib/api", () => ({
  loadUniversalIntegrations: vi.fn(),
  previewUsageImport: vi.fn(),
  commitUsageImport: vi.fn(),
  loadImportHistory: vi.fn(),
  formatTokens: (v: number) => new Intl.NumberFormat("en-US").format(v),
}));

const loadIntMock = vi.mocked(loadUniversalIntegrations);
const loadHistMock = vi.mocked(loadImportHistory);
const previewMock = vi.mocked(previewUsageImport);
const commitMock = vi.mocked(commitUsageImport);

beforeEach(() => {
  vi.clearAllMocks();
});

afterEach(() => {
  cleanup();
});

describe("IntegrationsView", () => {
  it("renders integration cards, import preview, and commit", async () => {
    loadIntMock.mockResolvedValue([
      {
        id: "python_sdk",
        name: "Python SDK",
        integration_type: "sdk",
        status: "active",
        capabilities: ["batch_submission"],
        events_collected: 4,
        last_event_at: "2026-06-10T10:00:00Z",
        documentation_link: "docs/SDK.md",
        instructions: "Initialize TokenTrack()",
      },
    ]);
    loadHistMock.mockResolvedValue([
      {
        id: 1,
        occurred_at: "2026-06-10T10:05:00Z",
        description: "Imported 2 event(s)",
        format: "jsonl",
        source_name: "usage.jsonl",
      },
    ]);
    previewMock.mockResolvedValue({
      format: "jsonl",
      total_rows: 1,
      valid_count: 1,
      invalid_count: 0,
      duplicate_count: 0,
      invalid_rows: [],
      sample_events: [],
    });
    commitMock.mockResolvedValue({
      format: "jsonl",
      source_name: "manual-upload.jsonl",
      total_rows: 1,
      valid_count: 1,
      invalid_count: 0,
      duplicate_count: 0,
      imported_count: 1,
      invalid_rows: [],
    });

    render(createElement(IntegrationsView));
    expect(await screen.findByText("Imported 2 event(s)")).toBeTruthy();

    const textarea = screen.getByLabelText("Import content");
    fireEvent.change(textarea, {
      target: { value: '{"provider":"OpenAI","model":"gpt-4o","input_tokens":10,"output_tokens":5,"started_at":"2026-06-01T10:00:00Z"}' },
    });

    fireEvent.click(screen.getByRole("button", { name: "Preview import" }));
    expect(await screen.findByText(/1 valid · 0 duplicates · 0 invalid/)).toBeTruthy();

    fireEvent.click(screen.getByRole("button", { name: "Commit import" }));
    await waitFor(() => expect(commitMock).toHaveBeenCalled());
  });
});
