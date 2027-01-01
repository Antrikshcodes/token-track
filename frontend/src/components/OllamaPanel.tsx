"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  ArrowDownLeft,
  ArrowUpRight,
  CheckCircle2,
  Cpu,
  Gauge,
  RefreshCw,
  Server,
  Timer,
  WifiOff,
} from "lucide-react";
import {
  formatDurationMs,
  formatTokens,
  loadOllamaDashboard,
  syncOllamaModels,
  testOllamaConnection,
  type OllamaDashboardData,
  type OllamaStatus,
} from "@/lib/api";

function formatTimestamp(iso: string | null): string {
  if (!iso) return "Never";
  const date = new Date(iso);
  if (Number.isNaN(date.getTime())) return "—";
  return date.toLocaleString("en-US", {
    month: "short",
    day: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}

function statusMeta(status: OllamaStatus["status"] | "connecting") {
  switch (status) {
    case "connected":
      return { label: "Connected", tone: "ok", icon: CheckCircle2 };
    case "connecting":
      return { label: "Connecting", tone: "pending", icon: RefreshCw };
    case "error":
      return { label: "Error", tone: "error", icon: AlertTriangle };
    default:
      return { label: "Disconnected", tone: "off", icon: WifiOff };
  }
}

export function OllamaPanel({
  period,
  onStatusChange,
}: {
  period: string;
  onStatusChange?: (status: OllamaStatus) => void;
}) {
  const [data, setData] = useState<OllamaDashboardData | null>(null);
  const [loading, setLoading] = useState(true);
  const [actionState, setActionState] = useState<"idle" | "connecting" | "syncing">("idle");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const fetchAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const result = await loadOllamaDashboard(period);
      setData(result);
      onStatusChange?.(result.status);
    } catch (reason: unknown) {
      setError(reason instanceof Error ? reason.message : "Could not load Ollama integration state.");
    } finally {
      setLoading(false);
    }
  }, [period, onStatusChange]);

  useEffect(() => {
    fetchAll();
  }, [fetchAll]);

  const handleReconnect = async () => {
    setActionState("connecting");
    setError(null);
    setNotice(null);
    try {
      const tested = await testOllamaConnection();
      onStatusChange?.(tested);
      if (tested.reachable) {
        setActionState("syncing");
        const syncRes = await syncOllamaModels();
        setNotice(
          `Synced ${syncRes.models_discovered} model${syncRes.models_discovered === 1 ? "" : "s"}` +
            (syncRes.models_added ? ` (+${syncRes.models_added} new)` : "") +
            (syncRes.models_removed ? ` (${syncRes.models_removed} removed)` : "")
        );
      }
      await fetchAll();
    } catch (reason: unknown) {
      setError(reason instanceof Error ? reason.message : "Failed to test Ollama connection.");
    } finally {
      setActionState("idle");
    }
  };

  const handleSync = async () => {
    setActionState("syncing");
    setError(null);
    setNotice(null);
    try {
      const syncRes = await syncOllamaModels();
      if (syncRes.error) {
        setError(syncRes.error);
      } else {
        setNotice(
          `Synchronized ${syncRes.models_discovered} installed model${syncRes.models_discovered === 1 ? "" : "s"}.`
        );
      }
      await fetchAll();
    } catch (reason: unknown) {
      setError(reason instanceof Error ? reason.message : "Model synchronization failed.");
    } finally {
      setActionState("idle");
    }
  };

  const effectiveStatus = actionState !== "idle" ? "connecting" : data?.status.status ?? "disconnected";
  const badge = statusMeta(effectiveStatus);
  const BadgeIcon = badge.icon;
  const overview = data?.usage.overview;
  const models = data?.usage.models ?? [];
  const installedCount = models.filter((m) => m.is_installed).length;
  const activity = data?.activity.items ?? [];
  const hasUsage = (overview?.total_requests ?? 0) > 0;
  const hasPartial = (overview?.partial_or_unavailable_requests ?? 0) > 0;

  return (
    <div className="ollama-stack">
      {error && (
        <div className="api-alert" role="alert">
          <span>{error}</span>
          <button onClick={fetchAll}>Retry</button>
        </div>
      )}

      {notice && (
        <div className="ollama-notice" role="status">
          <span>{notice}</span>
        </div>
      )}

      {/* Connection Panel */}
      <section className="card ollama-connection-card">
        <div className="ollama-conn-head">
          <div className="ollama-conn-title">
            <div className="metric-icon">
              <Server size={16} />
            </div>
            <div>
              <h2>Ollama Local Runtime</h2>
              <p>Local inference engine integration · {data?.status.endpoint ?? "http://127.0.0.1:11434"}</p>
            </div>
          </div>
          <div className="ollama-conn-actions">
            <span className={`ollama-badge tone-${badge.tone}`}>
              <BadgeIcon size={12} className={effectiveStatus === "connecting" ? "spin" : ""} />
              {badge.label}
            </span>
            <button
              className="subtle-button"
              onClick={handleReconnect}
              disabled={actionState !== "idle" || loading}
            >
              <RefreshCw size={12} className={actionState === "connecting" ? "spin" : ""} />
              {actionState === "connecting" ? "Connecting…" : "Reconnect"}
            </button>
            <button
              className="subtle-button"
              onClick={handleSync}
              disabled={actionState !== "idle" || loading}
            >
              {actionState === "syncing" ? "Syncing…" : "Sync models"}
            </button>
          </div>
        </div>

        <div className="ollama-conn-meta">
          <div>
            <span>ENDPOINT</span>
            <b>{data?.status.endpoint ?? "http://127.0.0.1:11434"}</b>
          </div>
          <div>
            <span>INSTALLED MODELS</span>
            <b>{loading ? "···" : formatTokens(data?.status.installed_model_count ?? installedCount)}</b>
          </div>
          <div>
            <span>LAST SYNC</span>
            <b>{loading ? "···" : formatTimestamp(data?.status.last_synced_at ?? null)}</b>
          </div>
          <div>
            <span>RUNTIME VERSION</span>
            <b>{data?.status.version ?? "—"}</b>
          </div>
        </div>

        {data?.status.last_error && (
          <div className="ollama-conn-error">
            <AlertTriangle size={13} />
            <span>{data.status.last_error}</span>
          </div>
        )}
      </section>

      {/* Usage Overview */}
      <div className="ollama-metrics-grid">
        <div className="metric card">
          <div className="metric-head">
            <span>Total tokens</span>
            <div className="metric-icon">
              <Gauge size={16} />
            </div>
          </div>
          <div className="metric-value">
            {loading ? "···" : hasUsage ? formatTokens(overview?.total_tokens ?? 0) : "0"}
          </div>
          <div className="metric-note">
            <span className="note-dot" />
            {hasUsage
              ? `${formatTokens(overview?.verified_requests ?? 0)} verified requests`
              : "No usage recorded"}
          </div>
        </div>

        <div className="metric card">
          <div className="metric-head">
            <span>Input tokens</span>
            <div className="metric-icon">
              <ArrowDownLeft size={16} />
            </div>
          </div>
          <div className="metric-value">
            {loading ? "···" : formatTokens(overview?.total_input_tokens ?? 0)}
          </div>
          <div className="metric-note">
            <span className="note-dot" />
            prompt_eval_count
          </div>
        </div>

        <div className="metric card">
          <div className="metric-head">
            <span>Output tokens</span>
            <div className="metric-icon">
              <ArrowUpRight size={16} />
            </div>
          </div>
          <div className="metric-value">
            {loading ? "···" : formatTokens(overview?.total_output_tokens ?? 0)}
          </div>
          <div className="metric-note">
            <span className="note-dot" />
            eval_count
          </div>
        </div>

        <div className="metric card">
          <div className="metric-head">
            <span>Total requests</span>
            <div className="metric-icon">
              <Activity size={16} />
            </div>
          </div>
          <div className="metric-value">
            {loading ? "···" : formatTokens(overview?.total_requests ?? 0)}
          </div>
          <div className="metric-note">
            <span className="note-dot" />
            {hasPartial
              ? `${formatTokens(overview?.partial_or_unavailable_requests ?? 0)} partial / unavailable`
              : "Instrumented requests"}
          </div>
        </div>

        <div className="metric card">
          <div className="metric-head">
            <span>Avg inference</span>
            <div className="metric-icon">
              <Timer size={16} />
            </div>
          </div>
          <div className="metric-value">
            {loading ? "···" : formatDurationMs(overview?.average_inference_duration_ms)}
          </div>
          <div className="metric-note">
            <span className="note-dot" />
            Model generation duration
          </div>
        </div>
      </div>

      {/* Model Analytics & Recent Activity */}
      <div className="lower-grid">
        <section className="card lower-card">
          <div className="panel-heading">
            <div>
              <h3>Model analytics</h3>
              <p>Installed and historical Ollama models</p>
            </div>
            <Cpu size={15} className="muted" />
          </div>

          {loading ? (
            <div className="table-empty">Loading Ollama models…</div>
          ) : models.length === 0 ? (
            <div className="table-empty">
              {data?.status.reachable
                ? "No models installed in Ollama yet. Pull a model with `ollama pull <model>` and sync."
                : "No Ollama models discovered yet. Connect to Ollama and click Sync models."}
            </div>
          ) : (
            <div className="ollama-table">
              <div className="ollama-model-head">
                <span>MODEL</span>
                <span>SPECS</span>
                <span>IN / OUT</span>
                <span>REQS</span>
                <span>AVG TIME</span>
              </div>
              {models.map((item) => (
                <div className="ollama-model-row" key={item.model_id}>
                  <div className="ollama-model-name">
                    <b>{item.model_name}</b>
                    <span className={`model-state ${item.is_installed ? "installed" : "removed"}`}>
                      {item.is_installed ? "installed" : "removed"}
                    </span>
                  </div>
                  <span className="mono-muted">
                    {[item.family, item.parameter_size, item.quantization_level].filter(Boolean).join(" · ") || "—"}
                  </span>
                  <span className="mono-val">
                    {formatTokens(item.input_tokens)} / {formatTokens(item.output_tokens)}
                  </span>
                  <span className="mono-val">{formatTokens(item.request_count)}</span>
                  <span className="mono-val">{formatDurationMs(item.average_inference_duration_ms)}</span>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="card lower-card">
          <div className="panel-heading">
            <div>
              <h3>Recent activity</h3>
              <p>Instrumented Ollama requests</p>
            </div>
            <Activity size={15} className="muted" />
          </div>

          {loading ? (
            <div className="table-empty">Loading recent activity…</div>
          ) : activity.length === 0 ? (
            <div className="table-empty">
              No Ollama requests recorded yet. Route requests through `/api/ollama/generate` or `/api/ollama/chat` to capture telemetry.
            </div>
          ) : (
            <div className="ollama-activity-list">
              {activity.map((item) => {
                const statusLabel =
                  item.accuracy_status === "verified" && !item.partial_telemetry
                    ? "verified"
                    : item.partial_telemetry
                      ? "partial"
                      : item.accuracy_status;
                return (
                  <div className="ollama-activity-row" key={item.id}>
                    <div>
                      <b>{item.model}</b>
                      <small>
                        {formatTimestamp(item.started_at)} · {item.stream ? "stream" : "sync"}
                      </small>
                    </div>
                    <div className="activity-tokens">
                      <span>
                        {item.input_tokens !== null ? formatTokens(item.input_tokens) : "—"} in ·{" "}
                        {item.output_tokens !== null ? formatTokens(item.output_tokens) : "—"} out
                      </span>
                      <small>
                        {item.total_tokens !== null ? `${formatTokens(item.total_tokens)} total` : "Total unavailable"} ·{" "}
                        {formatDurationMs(item.inference_duration_ms)}
                      </small>
                    </div>
                    <span className={`collection-pill status-${statusLabel}`}>{statusLabel}</span>
                  </div>
                );
              })}
            </div>
          )}
        </section>
      </div>

      {/* Honest Observation Scope Note */}
      <div className="privacy-note">
        <span className="privacy-mark">
          <Server size={15} />
        </span>
        <span>
          <b>Instrumented collection scope.</b>{" "}
          {data?.status.observation_note ??
            "TokenTrack records usage from requests routed through TokenTrack or explicitly ingested via /api/usage/events. Unrelated external apps calling Ollama directly are not automatically observed."}
        </span>
      </div>
    </div>
  );
}
