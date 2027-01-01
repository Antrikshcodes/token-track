"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertTriangle,
  Bell,
  Check,
  Download,
  Plus,
  Settings2,
  Trash2,
  Wallet,
} from "lucide-react";
import {
  buildExportUrl,
  clearUsageData,
  createBudget,
  deleteBudget,
  formatCosts,
  formatTokens,
  loadAdvancedAnalytics,
  loadBudgets,
  loadNotifications,
  loadSettings,
  toggleBudget,
  updateNotification,
  updateSettings,
  type AdvancedAnalyticsData,
  type BudgetItem,
  type NotificationItem,
  type UserPreferences,
} from "@/lib/api";

const presets = [
  { id: "today", label: "Today" },
  { id: "yesterday", label: "Yesterday" },
  { id: "7d", label: "Last 7 days" },
  { id: "30d", label: "Last 30 days" },
  { id: "90d", label: "Last 90 days" },
  { id: "this_month", label: "This month" },
  { id: "prev_month", label: "Prev month" },
  { id: "all", label: "All time" },
];

export function AnalyticsView() {
  const [preset, setPreset] = useState("7d");
  const [data, setData] = useState<AdvancedAnalyticsData | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await loadAdvancedAnalytics({ preset }));
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load advanced analytics.");
    } finally {
      setLoading(false);
    }
  }, [preset]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const s = data?.summary;

  return (
    <div className="phase5-stack">
      {error && (
        <div className="api-alert" role="alert">
          <span>{error}</span>
          <button onClick={refresh}>Retry</button>
        </div>
      )}

      <div className="phase5-toolbar">
        <div className="period-select" role="group" aria-label="Analytics range">
          {presets.map((p) => (
            <button key={p.id} className={preset === p.id ? "active" : ""} onClick={() => setPreset(p.id)}>
              {p.label}
            </button>
          ))}
        </div>
        <span className="data-badge">
          Pricing coverage: {s?.pricing_coverage_pct != null ? `${s.pricing_coverage_pct}%` : "—"}
        </span>
      </div>

      <div className="ollama-metrics-grid">
        <div className="metric card">
          <div className="metric-head"><span>Total tokens</span><div className="metric-icon"><Activity size={15} /></div></div>
          <div className="metric-value">{loading ? "···" : formatTokens(s?.total_tokens ?? 0)}</div>
          <div className="metric-note"><span className="note-dot" />
            {data?.growth.token_growth_pct != null ? `${data.growth.token_growth_pct > 0 ? "+" : ""}${data.growth.token_growth_pct}% vs prior` : "No prior comparison"}
          </div>
        </div>
        <div className="metric card">
          <div className="metric-head"><span>Verified cost</span><div className="metric-icon"><Wallet size={15} /></div></div>
          <div className="metric-value" style={{ fontSize: 18 }}>{loading ? "···" : formatCosts(s?.verified_costs ?? [])}</div>
          <div className="metric-note"><span className="note-dot" />From verified telemetry</div>
        </div>
        <div className="metric card">
          <div className="metric-head"><span>Estimated / imported cost</span><div className="metric-icon"><Wallet size={15} /></div></div>
          <div className="metric-value" style={{ fontSize: 18 }}>{loading ? "···" : formatCosts(s?.estimated_costs ?? [])}</div>
          <div className="metric-note"><span className="note-dot" />{s?.unpriced_events ?? 0} unpriced events</div>
        </div>
        <div className="metric card">
          <div className="metric-head"><span>Avg tokens / req</span><div className="metric-icon"><Activity size={15} /></div></div>
          <div className="metric-value">{loading ? "···" : formatTokens(Math.round(s?.average_tokens_per_request ?? 0))}</div>
          <div className="metric-note"><span className="note-dot" />{formatTokens(s?.event_count ?? 0)} requests</div>
        </div>
        <div className="metric card">
          <div className="metric-head"><span>Cost growth</span><div className="metric-icon"><Activity size={15} /></div></div>
          <div className="metric-value">
            {loading ? "···" : data?.growth.cost_growth_pct != null ? `${data.growth.cost_growth_pct > 0 ? "+" : ""}${data.growth.cost_growth_pct}%` : "—"}
          </div>
          <div className="metric-note"><span className="note-dot" />USD period comparison</div>
        </div>
      </div>

      <div className="lower-grid">
        <section className="card lower-card">
          <div className="panel-heading"><div><h3>Most frequent models</h3><p>Sorted by request count</p></div></div>
          {loading ? (
            <div className="table-empty">Loading models…</div>
          ) : !data?.most_frequent_models.length ? (
            <div className="table-empty">No model usage recorded in this period.</div>
          ) : (
            <div className="ollama-table">
              <div className="ollama-model-head"><span>MODEL</span><span>PROVIDER</span><span>TOKENS</span><span>REQS</span><span>AVG/REQ</span></div>
              {data.most_frequent_models.map((m) => (
                <div className="ollama-model-row" key={m.model_id}>
                  <b>{m.model}</b>
                  <span className="mono-muted">{m.provider}</span>
                  <span className="mono-val">{formatTokens(m.total_tokens)}</span>
                  <span className="mono-val">{formatTokens(m.event_count)}</span>
                  <span className="mono-val">{formatTokens(Math.round(m.average_tokens_per_request))}</span>
                </div>
              ))}
            </div>
          )}
        </section>

        <section className="card lower-card">
          <div className="panel-heading"><div><h3>Highest-cost models</h3><p>Calculated from explicit CostRates only</p></div></div>
          {loading ? (
            <div className="table-empty">Loading model costs…</div>
          ) : !data?.highest_cost_models.length ? (
            <div className="table-empty">No priced model usage in this period.</div>
          ) : (
            <div className="ollama-table">
              <div className="ollama-model-head"><span>MODEL</span><span>PROVIDER</span><span>TOTAL COST</span><span>REQS</span><span>AVG COST</span></div>
              {data.highest_cost_models.map((m) => (
                <div className="ollama-model-row" key={`${m.model_id}-${m.currency}`}>
                  <b>{m.model}</b>
                  <span className="mono-muted">{m.provider}</span>
                  <span className="mono-val">{m.currency} {m.total_cost}</span>
                  <span className="mono-val">{formatTokens(m.request_count)}</span>
                  <span className="mono-val">{m.currency} {m.average_cost_per_request}</span>
                </div>
              ))}
            </div>
          )}
        </section>
      </div>
    </div>
  );
}

export function BudgetsView() {
  const [budgets, setBudgets] = useState<BudgetItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [name, setName] = useState("");
  const [amount, setAmount] = useState("25");
  const [currency, setCurrency] = useState("USD");
  const [period, setPeriod] = useState<"daily" | "weekly" | "monthly" | "custom">("monthly");

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setBudgets(await loadBudgets());
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load budgets.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    const num = Number(amount);
    if (!name.trim() || !Number.isFinite(num) || num <= 0) return;
    await createBudget({ name: name.trim(), amount: num, currency, period });
    setName("");
    setShowCreate(false);
    await refresh();
  };

  return (
    <div className="phase5-stack">
      {error && (
        <div className="api-alert" role="alert">
          <span>{error}</span>
          <button onClick={refresh}>Retry</button>
        </div>
      )}

      <div className="phase5-toolbar">
        <span className="data-badge"><Wallet size={12} /> {budgets.length} configured budgets</span>
        <button className="subtle-button" onClick={() => setShowCreate((v) => !v)}>
          <Plus size={12} /> {showCreate ? "Cancel" : "New budget"}
        </button>
      </div>

      {showCreate && (
        <form className="card phase5-form" onSubmit={handleCreate}>
          <input placeholder="Budget name (e.g. Monthly Cloud Cap)" value={name} onChange={(e) => setName(e.target.value)} required />
          <input type="number" step="0.01" min="0.01" value={amount} onChange={(e) => setAmount(e.target.value)} aria-label="Budget amount" required />
          <select value={currency} onChange={(e) => setCurrency(e.target.value)}>
            <option value="USD">USD</option>
            <option value="EUR">EUR</option>
          </select>
          <select value={period} onChange={(e) => setPeriod(e.target.value as "daily" | "weekly" | "monthly" | "custom")}>
            <option value="daily">Daily</option>
            <option value="weekly">Weekly</option>
            <option value="monthly">Monthly</option>
            <option value="custom">Custom</option>
          </select>
          <button className="primary-button" type="submit" style={{ marginTop: 0 }}>Create budget</button>
        </form>
      )}

      {loading ? (
        <section className="card lower-card"><div className="table-empty">Loading budgets…</div></section>
      ) : budgets.length === 0 ? (
        <section className="card lower-card"><div className="table-empty">No budgets configured. Create a budget to track spending and receive threshold alerts.</div></section>
      ) : (
        <div className="cloud-grid">
          {budgets.map((b) => {
            const pct = Math.min(100, Math.max(0, b.percentage_consumed));
            const tone = b.percentage_consumed >= 100 ? "tone-error" : b.percentage_consumed >= 75 ? "tone-pending" : "tone-ok";
            return (
              <section className="card cloud-card" key={b.id}>
                <div className="cloud-card-head">
                  <div>
                    <h3>{b.name}</h3>
                    <small>{b.period} · {b.currency} {b.amount}</small>
                  </div>
                  <span className={`ollama-badge ${tone}`}>{b.percentage_consumed}%</span>
                </div>
                <div className="budget-bar-track"><div className="budget-bar-fill" style={{ width: `${pct}%` }} /></div>
                <div className="cloud-stats">
                  <div><span>SPENT</span><b>{b.currency} {b.current_spending}</b></div>
                  <div><span>REMAINING</span><b>{b.currency} {b.remaining_budget}</b></div>
                  <div><span>PROJECTED (EST.)</span><b>{b.projected_spending ? `${b.currency} ${b.projected_spending}` : "—"}</b></div>
                  <div><span>COVERAGE</span><b>{b.incomplete_cost_coverage ? `${b.unpriced_events} unpriced` : "Complete"}</b></div>
                </div>
                <div className="cloud-card-actions">
                  <button className="subtle-button" onClick={async () => { await toggleBudget(b.id, !b.enabled); await refresh(); }}>
                    {b.enabled ? "Disable" : "Enable"}
                  </button>
                  <button className="subtle-button" onClick={async () => { await deleteBudget(b.id); await refresh(); }} aria-label={`Delete ${b.name}`}>
                    <Trash2 size={12} /> Delete
                  </button>
                </div>
              </section>
            );
          })}
        </div>
      )}
    </div>
  );
}

export function NotificationsView({ onUnreadChange }: { onUnreadChange?: (count: number) => void }) {
  const [items, setItems] = useState<NotificationItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await loadNotifications(true);
      setItems(res.items);
      onUnreadChange?.(res.unread_count);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load notifications.");
    } finally {
      setLoading(false);
    }
  }, [onUnreadChange]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  return (
    <div className="phase5-stack">
      {error && <div className="api-alert" role="alert"><span>{error}</span><button onClick={refresh}>Retry</button></div>}
      <div className="phase5-toolbar">
        <span className="data-badge"><Bell size={12} /> {items.length} active notifications</span>
        <button className="subtle-button" onClick={refresh}>Evaluate & refresh</button>
      </div>
      <section className="card lower-card">
        {loading ? (
          <div className="table-empty">Checking alerts and notifications…</div>
        ) : items.length === 0 ? (
          <div className="table-empty">No active alerts. Budget warnings, provider errors, and usage spikes will appear here.</div>
        ) : (
          <div className="ollama-activity-list">
            {items.map((n) => (
              <div className="ollama-activity-row" key={n.id}>
                <div>
                  <b>{n.title} {!n.is_read && <span className="model-state installed">unread</span>}</b>
                  <small>{n.message}</small>
                </div>
                <div className="activity-tokens">
                  <span className={`collection-pill ${n.severity === "critical" ? "status-unavailable" : ""}`}>{n.severity}</span>
                </div>
                <div className="session-controls">
                  {!n.is_read && (
                    <button className="subtle-button" onClick={async () => { await updateNotification(n.id, { is_read: true }); await refresh(); }}>
                      <Check size={11} /> Mark read
                    </button>
                  )}
                  <button className="subtle-button" onClick={async () => { await updateNotification(n.id, { is_dismissed: true }); await refresh(); }}>
                    Dismiss
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

export function ReportsExportView() {
  const [dataset, setDataset] = useState("usage_events");
  const [format, setFormat] = useState<"csv" | "json">("csv");
  const [provider, setProvider] = useState("");
  const [accuracy, setAccuracy] = useState("");

  const href = buildExportUrl({
    dataset,
    format,
    provider: provider.trim() || undefined,
    accuracy_status: accuracy || undefined,
  });

  return (
    <div className="phase5-stack">
      <section className="card lower-card">
        <div className="panel-heading">
          <div>
            <h3>Reports & Data Export</h3>
            <p>Export usage, analytics, budgets, and alerts in CSV or JSON without exposing credentials</p>
          </div>
          <Download size={16} className="muted" />
        </div>
        <div className="phase5-form" style={{ marginTop: 14, padding: 0, border: 0 }}>
          <select value={dataset} onChange={(e) => setDataset(e.target.value)} aria-label="Export dataset">
            <option value="usage_events">All usage events</option>
            <option value="providers">Provider analytics</option>
            <option value="models">Model analytics</option>
            <option value="projects">Project analytics</option>
            <option value="agents">Agent analytics</option>
            <option value="sessions">Session analytics</option>
            <option value="budgets">Budget history</option>
            <option value="notifications">Alert history</option>
          </select>
          <select value={format} onChange={(e) => setFormat(e.target.value as "csv" | "json")} aria-label="Export format">
            <option value="csv">CSV</option>
            <option value="json">JSON</option>
          </select>
          <input placeholder="Filter provider (optional)" value={provider} onChange={(e) => setProvider(e.target.value)} />
          <select value={accuracy} onChange={(e) => setAccuracy(e.target.value)}>
            <option value="">All accuracy statuses</option>
            <option value="verified">verified</option>
            <option value="imported">imported</option>
            <option value="estimated">estimated</option>
            <option value="unavailable">unavailable</option>
          </select>
          <a className="primary-button" href={href} download style={{ marginTop: 0, textDecoration: "none" }}>
            Download {format.toUpperCase()}
          </a>
        </div>
      </section>
    </div>
  );
}

export function SettingsView() {
  const [prefs, setPrefs] = useState<UserPreferences | null>(null);
  const [loading, setLoading] = useState(true);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirmClear, setConfirmClear] = useState(false);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setPrefs(await loadSettings());
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load settings.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!prefs) return;
    setNotice(null);
    const updated = await updateSettings(prefs);
    setPrefs(updated);
    setNotice("Settings saved.");
  };

  const handleClear = async () => {
    if (!confirmClear) return;
    const res = await clearUsageData(true);
    setConfirmClear(false);
    setNotice(`Cleared ${res.usage_events_deleted} usage events and ${res.activity_events_deleted} activity events.`);
  };

  if (loading || !prefs) {
    return <section className="card lower-card"><div className="table-empty">{error || "Loading settings…"}</div></section>;
  }

  return (
    <form className="phase5-stack" onSubmit={handleSave}>
      {notice && <div className="ollama-notice" role="status"><span>{notice}</span></div>}
      <section className="card lower-card">
        <div className="panel-heading"><div><h3>General & Usage Preferences</h3><p>Persisted locally in SQLite</p></div><Settings2 size={15} className="muted" /></div>
        <div className="phase5-form" style={{ padding: "12px 0 0", border: 0 }}>
          <input
            value={prefs.general.display_name}
            onChange={(e) => setPrefs({ ...prefs, general: { ...prefs.general, display_name: e.target.value } })}
            aria-label="Display name"
            placeholder="Display name"
          />
          <select
            value={prefs.general.currency}
            onChange={(e) => setPrefs({ ...prefs, general: { ...prefs.general, currency: e.target.value } })}
            aria-label="Default currency"
          >
            <option value="USD">USD</option>
            <option value="EUR">EUR</option>
          </select>
          <input
            value={prefs.general.timezone}
            onChange={(e) => setPrefs({ ...prefs, general: { ...prefs.general, timezone: e.target.value } })}
            aria-label="Timezone"
            placeholder="Timezone (e.g. UTC)"
          />
          <select
            value={prefs.dashboard.default_date_range}
            onChange={(e) => setPrefs({ ...prefs, dashboard: { ...prefs.dashboard, default_date_range: e.target.value } })}
            aria-label="Default date range"
          >
            <option value="Today">Today</option>
            <option value="7 days">7 days</option>
            <option value="30 days">30 days</option>
            <option value="90 days">90 days</option>
            <option value="All time">All time</option>
          </select>
          <button className="primary-button" type="submit" style={{ marginTop: 0 }}>Save preferences</button>
        </div>
      </section>

      <section className="card lower-card">
        <div className="panel-heading"><div><h3>Privacy & Data Retention</h3><p>Export before deleting local history</p></div><AlertTriangle size={15} className="muted" /></div>
        <div className="cloud-card-actions" style={{ marginTop: 14, alignItems: "center" }}>
          <label style={{ display: "flex", alignItems: "center", gap: 6, fontSize: 11 }}>
            <input type="checkbox" checked={confirmClear} onChange={(e) => setConfirmClear(e.target.checked)} />
            Confirm permanent deletion of all local usage events
          </label>
          <button type="button" className="subtle-button" disabled={!confirmClear} onClick={handleClear}>
            Clear usage data
          </button>
        </div>
      </section>
    </form>
  );
}
