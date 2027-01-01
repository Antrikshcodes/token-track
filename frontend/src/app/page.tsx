"use client";

import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import { Area, AreaChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import {
  Activity, ArrowDownLeft, ArrowUpRight, Bell, Bot, Boxes, BriefcaseBusiness, ChevronDown,
  CircleDollarSign, Command, Cpu, Download, Gauge, LayoutDashboard, Menu, MonitorCog, PanelsTopLeft, type LucideIcon,
  Radio, Settings2, Timer, Workflow, X,
} from "lucide-react";
import { formatTokens, loadDashboard, loadNotifications, loadOllamaStatus, type DashboardData, type OllamaStatus } from "@/lib/api";
import { ProvidersHub } from "@/components/ProvidersHub";
import { AgentsView, ProjectsView, SessionsView, TimeAndActivityView } from "@/components/ProductivityViews";
import { IntegrationsView } from "@/components/IntegrationsView";
import { AnalyticsView, BudgetsView, NotificationsView, ReportsExportView, SettingsView } from "@/components/Phase7Views";

const primary = [
  { label: "Overview", icon: LayoutDashboard }, { label: "Analytics", icon: Activity },
  { label: "Providers", icon: Radio }, { label: "Models", icon: Cpu },
  { label: "Agents", icon: Bot }, { label: "Sessions", icon: PanelsTopLeft },
];
const workspace = [
  { label: "Time Intelligence", icon: Timer }, { label: "Projects", icon: BriefcaseBusiness },
  { label: "Budgets", icon: CircleDollarSign }, { label: "Reports", icon: Download },
  { label: "Notifications", icon: Bell }, { label: "Integrations", icon: Boxes },
];
const periods = ["Today", "7 days", "30 days", "90 days", "All time"];
const chartColors = ["#a78bfa", "#55d6be", "#c5c7cc", "#7183b6", "#c79272"];

function Sidebar({
  active,
  setActive,
  close,
  ollamaStatus,
  cloudCount,
}: {
  active: string;
  setActive: (page: string) => void;
  close: () => void;
  ollamaStatus: OllamaStatus | null;
  cloudCount: number;
}) {
  const connectedCount = (ollamaStatus?.reachable ? 1 : 0) + cloudCount;
  const dotClass = ollamaStatus?.status === "connected" ? "connected" : ollamaStatus?.status === "error" ? "error" : "";
  const engineSubtitle =
    ollamaStatus?.status === "connected"
      ? `Ollama · ${ollamaStatus.installed_model_count} model${ollamaStatus.installed_model_count === 1 ? "" : "s"}`
      : ollamaStatus?.status === "error"
        ? "Connection error"
        : "Waiting for setup";
  const group = (items: { label: string; icon: LucideIcon }[]) => items.map(({ label, icon: Icon }) => (
    <button key={label} className={`nav-item ${active === label ? "selected" : ""}`} onClick={() => { setActive(label); close(); }}>
      <Icon size={17} strokeWidth={1.8} /><span>{label}</span>{label === "Providers" && <span className="nav-count">{connectedCount}</span>}
    </button>
  ));
  return <aside className="sidebar">
    <div className="brand"><div className="brand-mark"><Command size={19} /></div><div><strong>tokentrack</strong><span>LOCAL INTELLIGENCE</span></div><button className="mobile-close" onClick={close} aria-label="Close navigation"><X size={18} /></button></div>
    <div className="side-scroll"><div className="nav-section"><div className="section-label">WORKSPACE</div>{group(primary)}</div>
      <div className="nav-section"><div className="section-label">INSIGHTS</div>{group(workspace)}</div>
      <div className="nav-section"><div className="section-label">PREFERENCES</div>{group([{ label: "Settings", icon: Settings2 }])}</div>
    </div>
    <div className="sidebar-bottom"><button type="button" className="local-status" style={{ width: "100%", textAlign: "left" }} onClick={() => { setActive("Providers"); close(); }}><span className={`status-dot ${dotClass}`}/><div><b>Local engine</b><small>{engineSubtitle}</small></div><ChevronDown size={15} className="muted"/></button><div className="profile"><div className="avatar" aria-hidden="true">A</div><div><b>Local workspace</b><small>Personal edition</small></div><Boxes size={16} className="muted" aria-hidden="true"/></div></div>
  </aside>;
}

function Metric({ label, value, unit, icon: Icon, note }: { label: string; value: string; unit?: string; icon: LucideIcon; note: string }) {
  return <motion.div className="metric card" initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: .28 }}>
    <div className="metric-head"><span>{label}</span><div className="metric-icon"><Icon size={16}/></div></div>
    <div className="metric-value">{value}{unit && <small>{unit}</small>}</div><div className="metric-note"><span className="note-dot"/>{note}</div>
  </motion.div>;
}

function EmptyPanel({ title, icon: Icon, message }: { title: string; icon: LucideIcon; message: string }) {
  return <div className="empty-panel"><div className="empty-icon"><Icon size={19}/></div><b>{title}</b><p>{message}</p></div>;
}

export default function Home() {
  const [active, setActive] = useState("Overview");
  const [period, setPeriod] = useState("7 days");
  const [mobileOpen, setMobileOpen] = useState(false);
  const [data, setData] = useState<DashboardData | null>(null);
  const [ollamaStatus, setOllamaStatus] = useState<OllamaStatus | null>(null);
  const [cloudCount, setCloudCount] = useState(0);
  const [unreadAlerts, setUnreadAlerts] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [retryKey, setRetryKey] = useState(0);
  const overview = active === "Overview";
  const providersView = active === "Providers";
  useEffect(() => {
    let current = true;
    loadOllamaStatus(false).then((status) => { if (current) setOllamaStatus(status); }).catch(() => { /* handled in Providers panel */ });
    loadNotifications(false).then((res) => { if (current) setUnreadAlerts(res.unread_count); }).catch(() => {});
    return () => { current = false; };
  }, []);
  useEffect(() => {
    let current = true;
    setLoading(true);
    setError(null);
    setData(null);
    loadDashboard(period).then((result) => { if (current) setData(result); }).catch((reason: unknown) => {
      if (current) setError(reason instanceof Error ? reason.message : "The local service could not load dashboard data.");
    }).finally(() => { if (current) setLoading(false); });
    return () => { current = false; };
  }, [period, retryKey]);
  const hasUsage = (data?.overview.event_count ?? 0) > 0;
  const metric = (value: number | undefined) => loading ? "···" : value === undefined ? "—" : formatTokens(value);
  const providerTokens = data?.providers.reduce((total, item) => total + item.total_tokens, 0) ?? 0;
  const chartHasTokens = data?.daily.some((item) => item.event_count > item.unknown_token_events) ?? false;
  return <div className="app-shell">
    {mobileOpen && <button className="scrim" aria-label="Close navigation" onClick={() => setMobileOpen(false)} />}
    <div className={`sidebar-wrap ${mobileOpen ? "open" : ""}`}><Sidebar active={active} setActive={setActive} close={() => setMobileOpen(false)} ollamaStatus={ollamaStatus} cloudCount={cloudCount}/></div>
    <main className="main-area">
      <header className="topbar"><div className="crumb"><button className="mobile-menu" onClick={() => setMobileOpen(true)} aria-label="Open navigation"><Menu size={19}/></button><span>Workspace</span><span className="slash">/</span><b>{active}</b></div><div className="top-actions"><button className="icon-button" aria-label="Open notifications" onClick={() => setActive("Notifications")}><Bell size={16}/>{unreadAlerts > 0 && <span className="nav-count" style={{ marginLeft: 4 }}>{unreadAlerts}</span>}</button><button className="connection" style={{ background: "none", border: 0, padding: 0 }} onClick={() => setActive("Providers")}><span className={`status-dot ${ollamaStatus?.status === "connected" ? "connected" : ollamaStatus?.status === "error" ? "error" : ""}`}/>{ollamaStatus?.status === "connected" ? "Ollama connected" : ollamaStatus?.status === "error" ? "Local error" : "Collector offline"}</button><button className="icon-button" aria-label="Open settings" onClick={() => setActive("Settings")}><MonitorCog size={17}/></button></div></header>
      <div className="content">
        <div className="page-heading"><div><div className="eyebrow">YOUR AI, IN PERSPECTIVE</div><h1>{overview ? "Overview" : active}</h1><p>{overview ? "A clear view of your AI activity, all in one place." : `Your ${active.toLowerCase()} intelligence, gathered in one place.`}</p></div><div className="period-select" role="group" aria-label="Reporting period">{periods.map((item) => <button key={item} className={period === item ? "active" : ""} onClick={() => setPeriod(item)}>{item}</button>)}</div></div>
        {overview ? <>
          {error && <div className="api-alert" role="alert"><span>{error}</span><button onClick={() => setRetryKey((value) => value + 1)}>Retry</button></div>}
          <div className="metrics-grid"><Metric label="Total tokens" value={data && hasUsage && data.overview.known_token_events === 0 ? "—" : metric(data?.overview.total_tokens)} icon={Gauge} note={loading ? "Loading local data" : data && data.overview.unknown_token_events ? `${formatTokens(data.overview.unknown_token_events)} events lack token counts` : hasUsage ? `${formatTokens(data?.overview.event_count ?? 0)} tracked requests` : "No usage recorded"}/><Metric label="Input tokens" value={metric(data?.overview.input_tokens)} icon={ArrowDownLeft} note={data?.overview.unknown_token_events ? "Some event counts unavailable" : hasUsage ? "From recorded events" : "No input usage recorded"}/><Metric label="Output tokens" value={metric(data?.overview.output_tokens)} icon={ArrowUpRight} note={data?.overview.unknown_token_events ? "Some event counts unavailable" : hasUsage ? "From recorded events" : "No output usage recorded"}/><Metric label="Sessions" value={metric(data?.overview.session_count)} icon={Workflow} note={hasUsage ? "Distinct linked sessions" : "No sessions recorded"}/></div>
          <div className="section-title"><div><h2>Usage overview</h2><p>Verified and imported activity for {period.toLowerCase()}</p></div><span className="data-badge"><span className="status-dot"/>Database source</span></div>
          <div className="charts-grid"><section className="chart-card card"><div className="panel-heading"><div><h3>Token activity</h3><p>Daily total tokens recorded</p></div><span className="subtle-button">Tokens</span></div>{chartHasTokens ? <div className="usage-chart"><ResponsiveContainer width="100%" height="100%"><AreaChart data={data?.daily ?? []} margin={{ top: 12, right: 8, left: -18, bottom: 0 }}><defs><linearGradient id="tokensFill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#a78bfa" stopOpacity={.28}/><stop offset="95%" stopColor="#a78bfa" stopOpacity={0}/></linearGradient></defs><CartesianGrid stroke="#2c2e33" vertical={false}/><XAxis dataKey="period" tick={{ fill: "#777982", fontSize: 9 }} axisLine={false} tickLine={false}/><YAxis tick={{ fill: "#777982", fontSize: 9 }} axisLine={false} tickLine={false}/><Tooltip contentStyle={{ background: "#222429", border: "1px solid #383a40", borderRadius: 6, color: "#eee", fontSize: 10 }} formatter={(value) => [formatTokens(Number(value)), "Tokens"]}/><Area type="monotone" dataKey="total_tokens" stroke="#a78bfa" strokeWidth={2} fill="url(#tokensFill)"/></AreaChart></ResponsiveContainer></div> : <EmptyPanel title={loading ? "Loading local activity" : error ? "Activity is unavailable" : data?.daily.length ? "Token counts unavailable" : "Your activity will appear here"} icon={Activity} message={loading ? "Reading totals from the local database." : error ? "Check that the local service is running, then retry." : data?.daily.length ? "This period has events without usable token counts." : "Connect a local provider or import usage data to start building your history."}/>}<div className="chart-legend"><span><i className="legend-input"/>Recorded tokens</span></div></section>
            <section className="chart-card card"><div className="panel-heading"><div><h3>Provider mix</h3><p>Share of tracked tokens</p></div><span className="more-button">{data?.providers.length ?? 0}</span></div>{providerTokens > 0 ? <><div className="provider-chart"><ResponsiveContainer width="100%" height="100%"><PieChart><Pie data={data?.providers ?? []} dataKey="total_tokens" nameKey="provider" innerRadius={48} outerRadius={68} paddingAngle={3} stroke="none">{data?.providers.map((entry, index) => <Cell key={entry.provider_id} fill={chartColors[index % chartColors.length]}/>)}</Pie><Tooltip contentStyle={{ background: "#222429", border: "1px solid #383a40", borderRadius: 6, color: "#eee", fontSize: 10 }} formatter={(value) => [formatTokens(Number(value)), "Tokens"]}/></PieChart></ResponsiveContainer></div><div className="provider-foot">{data?.providers.slice(0, 4).map((provider, index) => <span key={provider.provider_id}><i style={{ background: chartColors[index % chartColors.length] }}/>{provider.provider} · {Math.round(provider.share * 100)}%</span>)}</div></> : <EmptyPanel title={loading ? "Loading providers" : data?.providers.length ? "Provider token counts unavailable" : "No providers connected"} icon={Radio} message={loading ? "Summarizing tracked provider usage." : data?.providers.length ? "Provider events exist but their token totals were unavailable." : "Provider usage will be summarized after the first event is recorded."}/>}</section></div>
          <div className="lower-grid"><section className="card lower-card"><div className="panel-heading"><div><h3>Model activity</h3><p>Most used models this period</p></div><button className="text-button" onClick={() => setActive("Models")}>View models <ArrowUpRight size={14}/></button></div><div className="table-head"><span>MODEL</span><span>PROVIDER</span><span>TOKENS</span></div>{data?.models.length ? data.models.slice(0, 5).map((item) => <div className="model-row" key={item.model_id}><span>{item.model}</span><span>{item.provider}</span><b>{item.event_count === item.unknown_token_events ? "—" : formatTokens(item.total_tokens)}</b></div>) : <div className="table-empty">{loading ? "Loading model usage…" : "No model activity to show yet"}</div>}</section><section className="card lower-card time-card"><div className="panel-heading"><div><h3>Inference time</h3><p>AI generation time only</p></div><Timer size={16} className="muted"/></div><div className="time-empty"><div><span>RECORDED INFERENCE</span><b>{data ? `${(data.overview.inference_duration_ms / 1000).toFixed(1)}s` : loading ? "···" : "—"}</b></div></div><button className="method-link" onClick={() => setActive("Time Intelligence")}>Human work time is measured separately <ArrowUpRight size={13}/></button></section></div>
          <div className="privacy-note"><span className="privacy-mark"><Command size={15}/></span><span><b>Your data stays yours.</b> Usage is stored locally. No numbers are estimated until you choose an estimation source.</span><button onClick={() => setActive("Providers")}>Explore providers <ArrowUpRight size={14}/></button></div>
        </> : providersView ? <ProvidersHub period={period} onOllamaStatusChange={setOllamaStatus} onCloudCountChange={setCloudCount} />
          : active === "Agents" ? <AgentsView />
          : active === "Projects" ? <ProjectsView />
          : active === "Sessions" ? <SessionsView />
          : active === "Time Intelligence" ? <TimeAndActivityView period={period} />
          : active === "Analytics" ? <AnalyticsView />
          : active === "Budgets" ? <BudgetsView />
          : active === "Notifications" ? <NotificationsView onUnreadChange={setUnreadAlerts} />
          : active === "Reports" ? <ReportsExportView />
          : active === "Settings" ? <SettingsView />
          : active === "Integrations" ? <IntegrationsView />
          : <section className="page-empty card"><div className="page-empty-icon"><PanelsTopLeft size={21}/></div><h2>{active} is ready for your data</h2><p>This view will populate from the local TokenTrack database as integrations and tracking features are connected.</p><button className="primary-button" onClick={() => setActive("Overview")}>Back to overview</button></section>}
        <footer><span>TOKENTRACK <i>·</i> LOCAL-FIRST AI INTELLIGENCE</span><span>LOCAL DATABASE: <b>{loading ? "SYNCING" : error ? "UNAVAILABLE" : `${formatTokens(data?.overview.event_count ?? 0)} EVENTS`}</b></span></footer>
      </div>
    </main>
  </div>;
}
