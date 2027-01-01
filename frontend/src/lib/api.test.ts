import { afterEach, describe, expect, it, vi } from "vitest";
import { dateRangeFor, formatTokens, loadDashboard } from "./api";

afterEach(() => vi.unstubAllGlobals());

describe("dashboard API helpers", () => {
  it("formats token counts without abbreviating them", () => {
    expect(formatTokens(1234567)).toBe("1,234,567");
  });

  it("creates inclusive UTC ranges for the selected number of days", () => {
    const range = dateRangeFor("7 days", new Date("2026-12-31T16:30:00.000Z"));
    expect(range.start_at).toBe("2026-12-25T00:00:00.000Z");
    expect(range.end_at).toBe("2026-12-31T23:59:59.999Z");
  });

  it("leaves all-time filters unset", () => {
    expect(dateRangeFor("All time")).toEqual({});
  });

  it("loads overview, provider, model, and daily data from the API", async () => {
    const responses = [
      { total_tokens: 0, input_tokens: 0, output_tokens: 0, event_count: 0, session_count: 0, inference_duration_ms: 0, known_token_events: 0, unknown_token_events: 0 },
      [], [], [],
    ];
    const fetchMock = vi.fn().mockImplementation(async () => new Response(JSON.stringify(responses.shift()), { status: 200 }));
    vi.stubGlobal("fetch", fetchMock);
    const result = await loadDashboard("All time");
    expect(result.overview.event_count).toBe(0);
    expect(fetchMock).toHaveBeenCalledTimes(4);
  });

  it("converts a backend failure into a safe dashboard error", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("private server detail", { status: 500 })));
    await expect(loadDashboard("All time")).rejects.toThrow("local service returned an error (500)");
  });
});
