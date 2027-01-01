"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Cloud,
  Database,
  KeyRound,
  Layers,
  RefreshCw,
  ShieldCheck,
  Timer,
  Trash2,
  WifiOff,
} from "lucide-react";
import {
  configureCloudProvider,
  formatDurationMs,
  formatTokens,
  loadCloudProviders,
  loadUnifiedAnalytics,
  syncCloudProvider,
  testCloudProvider,
  type CloudProviderSummary,
  type OllamaStatus,
  type UnifiedAnalytics,
} from "@/lib/api";
import { OllamaPanel } from "@/components/OllamaPanel";

function formatShortTime(iso: string | null): string {
  if (!iso) return "Never";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleString("en-US", { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
}

function badgeForStatus(status: string) {
  if (status === "connected") return { label: "Connected", tone: "ok", icon: CheckCircle2 };
  if (status === "configured") return { label: "Configured", tone: "pending", icon: ShieldCheck };
  if (status === "error") return { label: "Error", tone: "error", icon: AlertTriangle };
  return { label: "Disconnected", tone: "off", icon: WifiOff };
}

export function ProvidersHub({
  period,
  onOllamaStatusChange,
  onCloudCountChange,
}: {
  period: string;
  onOllamaStatusChange?: (status: OllamaStatus) => void;
  onCloudCountChange?: (connectedCount: number) => void;
}) {
  const [providers, setProviders] = useState<CloudProviderSummary[]>([]);
  const [unified, setUnified] = useState<UnifiedAnalytics | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [busyProvider, setBusyProvider] = useState<string | null>(null);
  const [editingKeyFor, setEditingKeyFor] = useState<string | null>(null);
  const [keyInput, setKeyInput] = useState("");

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [provList, unifiedData] = await Promise.all([loadCloudProviders(), loadUnifiedAnalytics(period)]);
      setProviders(provList);
      setUnified(unifiedData);
      onCloudCountChange?.(provList.filter((p) => p.status === "connected" || p.configured).length);
    } catch (reason: unknown) {
      setError(reason instanceof Error ? reason.message : "Could not load provider integrations.");
    } finally {
      setLoading(false);
    }
  }, [period, onCloudCountChange]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const handleSaveKey = async (providerId: string) => {
    if (!keyInput.trim()) return;
    setBusyProvider(providerId);
    setError(null);
    setNotice(null);
    try {
      await configureCloudProvider(providerId, { api_key: keyInput.trim() });
      setKeyInput("");
      setEditingKeyFor(null);
      setNotice(`Saved masked credential for ${providerId}.`);
      await refresh();
    } catch (reason: unknown) {
      setError(reason instanceof Error ? reason.message : "Failed to save credential.");
    } finally {
      setBusyProvider(null);
    }
  };

  const handleClearKey = async (providerId: string) => {
    setBusyProvider(providerId);
    setError(null);
    setNotice(null);
    try {
      await configureCloudProvider(providerId, { clear: true });
      setNotice(`Cleared stored credential for ${providerId}.`);
      await refresh();
    } catch (reason: unknown) {
      setError(reason instanceof Error ? reason.message : "Failed to clear credential.");
    } finally {
      setBusyProvider(null);
    }
  };

  const handleTest = async (providerId: string) => {
    setBusyProvider(providerId);
    setError(null);
    setNotice(null);
    try {
      const res = await testCloudProvider(providerId);
      if (res.reachable) {
        setNotice(`${res.provider} connected (${res.model_count ?? 0} models, ${res.latency_ms ?? 0} ms).`);
      } else if (res.error) {
        setError(res.error);
      }
      await refresh();
    } catch (reason: unknown) {
      setError(reason instanceof Error ? reason.message : "Connection test failed.");
    } finally {
      setBusyProvider(null);
    }
  };

  const handleSync = async (providerId: string) => {
    setBusyProvider(providerId);
    setError(null);
    setNotice(null);
    try {
      const res = await syncCloudProvider(providerId);
      if (res.error) {
        setError(res.error);
      } else {
        setNotice(`Synced ${res.models_discovered} models for ${providerId}.`);
      }
      await refresh();
    } catch (reason: unknown) {
      setError(reason instanceof Error ? reason.message : "Model sync failed.");
    } finally {
      setBusyProvider(null);
    }
  };

  const ov = unified?.overview;

  return (
    <div className="providers-hub">
      {error && (
        <div className="api-alert" role="alert">
          <span>{error}</span>
          <button onClick={refresh}>Retry</button>
        </div>
      )}
      {notice && (
        <div className="ollama-notice" role="status">
          <span>{notice}</span>
        </div>
      )}

      {/* Unified Multi-Provider Analytics */}
      <section className="card unified-section">
        <div className="panel-heading">
          <div>
            <h3>Unified Multi-Provider Analytics</h3>
            <p>Combined local and cloud AI telemetry for {period.toLowerCase()}</p>
          </div>
          <span className="data-badge">
            <Layers size={12} />
            {loading ? "···" : `${ov?.active_providers ?? 0} active providers`}
          </span>
        </div>

        <div className="ollama-metrics-grid" style={{ marginTop: 14 }}>
          <div className="metric card">
            <div className="metric-head"><span>Total tokens</span><div className="metric-icon"><Activity size={15} /></div></div>
            <div className="metric-value">{loading ? "···" : formatTokens(ov?.total_tokens ?? 0)}</div>
            <div className="metric-note"><span className="note-dot" />{formatTokens(ov?.total_requests ?? 0)} requests</div>
          </div>
          <div className="metric card">
            <div className="metric-head"><span>Input / Output</span><div className="metric-icon"><Database size={15} /></div></div>
            <div className="metric-value" style={{ fontSize: 18 }}>
              {loading ? "···" : `${formatTokens(ov?.input_tokens ?? 0)} / ${formatTokens(ov?.output_tokens ?? 0)}`}
            </div>
            <div className="metric-note"><span className="note-dot" />Prompt & completion</div>
          </div>
          <div className="metric card">
            <div className="metric-head"><span>Cached tokens</span><div className="metric-icon"><ShieldCheck size={15} /></div></div>
            <div className="metric-value">{loading ? "···" : formatTokens(ov?.cached_tokens ?? 0)}</div>
            <div className="metric-note"><span className="note-dot" />Prompt cache hits</div>
          </div>
          <div className="metric card">
            <div className="metric-head"><span>Avg duration</span><div className="metric-icon"><Timer size={15} /></div></div>
            <div className="metric-value">{loading ? "···" : formatDurationMs(ov?.average_duration_ms)}</div>
            <div className="metric-note"><span className="note-dot" />Across all providers</div>
          </div>
          <div className="metric card">
            <div className="metric-head"><span>Estimated cost</span><div className="metric-icon"><Cloud size={15} /></div></div>
            <div className="metric-value" style={{ fontSize: 18 }}>
              {loading
                ? "···"
                : unified?.costs.estimated_totals.length
                  ? unified.costs.estimated_totals.map((c) => `${c.currency} ${c.amount}`).join(" · ")
                  : "Unpriced"}
            </div>
            <div className="metric-note">
              <span className="note-dot" />
              {unified?.costs.unpriced_events ? `${unified.costs.unpriced_events} unpriced events` : "Explicit rates only"}
            </div>
          </div>
        </div>

        {unified && unified.providers.length > 0 && (
          <div className="ollama-table" style={{ marginTop: 16 }}>
            <div className="ollama-model-head">
              <span>PROVIDER</span>
              <span>TYPE</span>
              <span>IN / OUT (CACHED)</span>
              <span>REQS</span>
              <span>AVG TIME</span>
            </div>
            {unified.providers.map((row) => (
              <div className="ollama-model-row" key={row.provider_id}>
                <div className="ollama-model-name">
                  <b>{row.provider}</b>
                  <span className="model-state">{Math.round(row.share * 100)}%</span>
                </div>
                <span className="mono-muted">{row.provider_type}</span>
                <span className="mono-val">
                  {formatTokens(row.input_tokens)} / {formatTokens(row.output_tokens)}
                  {row.cached_tokens > 0 ? ` (${formatTokens(row.cached_tokens)})` : ""}
                </span>
                <span className="mono-val">{formatTokens(row.request_count)}</span>
                <span className="mono-val">{formatDurationMs(row.average_duration_ms)}</span>
              </div>
            ))}
          </div>
        )}
      </section>

      {/* Cloud Provider Cards */}
      <div className="section-title">
        <div>
          <h2>Cloud AI Providers</h2>
          <p>OpenAI, Anthropic, and Google Gemini — masked credentials, model discovery, and instrumented usage</p>
        </div>
      </div>

      <div className="cloud-grid">
        {providers.map((prov) => {
          const badge = badgeForStatus(prov.status);
          const BadgeIcon = badge.icon;
          const isBusy = busyProvider === prov.provider_id;
          const isEditing = editingKeyFor === prov.provider_id;
          return (
            <section className="card cloud-card" key={prov.provider_id}>
              <div className="cloud-card-head">
                <div>
                  <h3>{prov.display_name}</h3>
                  <small>{prov.endpoint}</small>
                </div>
                <span className={`ollama-badge tone-${badge.tone}`}>
                  <BadgeIcon size={12} />
                  {badge.label}
                </span>
              </div>

              <div className="cloud-stats">
                <div><span>MODELS</span><b>{formatTokens(prov.model_count)}</b></div>
                <div><span>REQUESTS</span><b>{formatTokens(prov.request_count)}</b></div>
                <div><span>TOKENS</span><b>{formatTokens(prov.total_tokens)}</b></div>
                <div><span>LAST COLLECTED</span><b>{formatShortTime(prov.last_collected_at)}</b></div>
              </div>

              <div className="cloud-cred-row">
                <KeyRound size={13} className="muted" />
                <span>
                  {prov.configured
                    ? `Key: ${prov.masked_key} (${prov.credential_source})`
                    : "No API key configured"}
                </span>
                <button
                  className="text-button"
                  onClick={() => {
                    setEditingKeyFor(isEditing ? null : prov.provider_id);
                    setKeyInput("");
                  }}
                >
                  {isEditing ? "Cancel" : prov.configured ? "Update key" : "Add key"}
                </button>
                {prov.configured && prov.credential_source === "local_store" && (
                  <button
                    className="icon-button"
                    aria-label={`Clear ${prov.display_name} key`}
                    onClick={() => handleClearKey(prov.provider_id)}
                    disabled={isBusy}
                  >
                    <Trash2 size={13} />
                  </button>
                )}
              </div>

              {isEditing && (
                <div className="cloud-key-form">
                  <input
                    type="password"
                    placeholder={`Enter ${prov.display_name} API key`}
                    value={keyInput}
                    onChange={(e) => setKeyInput(e.target.value)}
                    aria-label={`${prov.display_name} API key`}
                  />
                  <button
                    className="subtle-button"
                    disabled={isBusy || !keyInput.trim()}
                    onClick={() => handleSaveKey(prov.provider_id)}
                  >
                    Save
                  </button>
                </div>
              )}

              {prov.last_error && (
                <div className="ollama-conn-error">
                  <AlertTriangle size={12} />
                  <span>{prov.last_error}</span>
                </div>
              )}

              <div className="cloud-card-actions">
                <button className="subtle-button" disabled={isBusy} onClick={() => handleTest(prov.provider_id)}>
                  <RefreshCw size={12} className={isBusy ? "spin" : ""} />
                  Test connection
                </button>
                <button className="subtle-button" disabled={isBusy} onClick={() => handleSync(prov.provider_id)}>
                  Sync models
                </button>
              </div>
            </section>
          );
        })}
      </div>

      {/* Local Ollama Runtime */}
      <div className="section-title">
        <div>
          <h2>Local Runtime</h2>
          <p>Locally hosted Ollama instance</p>
        </div>
      </div>
      <OllamaPanel period={period} onStatusChange={onOllamaStatusChange} />
    </div>
  );
}
