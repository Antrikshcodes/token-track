"use client";

import { useState } from "react";
import { motion } from "framer-motion";
import {
  Activity, ArrowDownLeft, ArrowUpRight, Bot, Boxes, BriefcaseBusiness, ChevronDown,
  CircleDollarSign, Command, Cpu, Gauge, LayoutDashboard, Menu, MonitorCog, PanelsTopLeft, type LucideIcon,
  Radio, Settings2, Sparkles, Timer, Workflow, X,
} from "lucide-react";

const primary = [
  { label: "Overview", icon: LayoutDashboard }, { label: "Analytics", icon: Activity },
  { label: "Providers", icon: Radio }, { label: "Models", icon: Cpu },
  { label: "Agents", icon: Bot }, { label: "Sessions", icon: PanelsTopLeft },
];
const workspace = [
  { label: "Time Intelligence", icon: Timer }, { label: "Projects", icon: BriefcaseBusiness },
  { label: "Costs", icon: CircleDollarSign }, { label: "Flex Studio", icon: Sparkles },
];
const periods = ["Today", "7 days", "30 days", "90 days", "All time"];

function Sidebar({ active, setActive, close }: { active: string; setActive: (page: string) => void; close: () => void }) {
  const group = (items: { label: string; icon: LucideIcon }[]) => items.map(({ label, icon: Icon }) => (
    <button key={label} className={`nav-item ${active === label ? "selected" : ""}`} onClick={() => { setActive(label); close(); }}>
      <Icon size={17} strokeWidth={1.8} /><span>{label}</span>{label === "Providers" && <span className="nav-count">0</span>}
    </button>
  ));
  return <aside className="sidebar">
    <div className="brand"><div className="brand-mark"><Command size={19} /></div><div><strong>tokentrack</strong><span>LOCAL INTELLIGENCE</span></div><button className="mobile-close" onClick={close} aria-label="Close navigation"><X size={18} /></button></div>
    <div className="side-scroll"><div className="nav-section"><div className="section-label">WORKSPACE</div>{group(primary)}</div>
      <div className="nav-section"><div className="section-label">INSIGHTS</div>{group(workspace)}</div>
      <div className="nav-section"><div className="section-label">PREFERENCES</div>{group([{ label: "Settings", icon: Settings2 }])}</div>
    </div>
    <div className="sidebar-bottom"><div className="local-status"><span className="status-dot"/><div><b>Local engine</b><small>Waiting for setup</small></div><ChevronDown size={15} className="muted"/></div><div className="profile"><div className="avatar">A</div><div><b>Local workspace</b><small>Personal edition</small></div><Boxes size={16} className="muted"/></div></div>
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
  const overview = active === "Overview";
  return <div className="app-shell">
    {mobileOpen && <button className="scrim" aria-label="Close navigation" onClick={() => setMobileOpen(false)} />}
    <div className={`sidebar-wrap ${mobileOpen ? "open" : ""}`}><Sidebar active={active} setActive={setActive} close={() => setMobileOpen(false)}/></div>
    <main className="main-area">
      <header className="topbar"><div className="crumb"><button className="mobile-menu" onClick={() => setMobileOpen(true)} aria-label="Open navigation"><Menu size={19}/></button><span>Workspace</span><span className="slash">/</span><b>{active}</b></div><div className="top-actions"><div className="connection"><span className="status-dot"/>Collector offline</div><button className="icon-button" aria-label="Open settings" onClick={() => setActive("Settings")}><MonitorCog size={17}/></button></div></header>
      <div className="content">
        <div className="page-heading"><div><div className="eyebrow">YOUR AI, IN PERSPECTIVE</div><h1>{overview ? "Overview" : active}</h1><p>{overview ? "A clear view of your AI activity, all in one place." : `Your ${active.toLowerCase()} intelligence, gathered in one place.`}</p></div><div className="period-select" role="group" aria-label="Reporting period">{periods.map((item) => <button key={item} className={period === item ? "active" : ""} onClick={() => setPeriod(item)}>{item}</button>)}</div></div>
        {overview ? <>
          <div className="metrics-grid"><Metric label="Total tokens" value="—" icon={Gauge} note="No usage recorded"/><Metric label="Input tokens" value="—" icon={ArrowDownLeft} note="Awaiting provider data"/><Metric label="Output tokens" value="—" icon={ArrowUpRight} note="Awaiting provider data"/><Metric label="Sessions" value="—" icon={Workflow} note="No sessions recorded"/></div>
          <div className="section-title"><div><h2>Usage overview</h2><p>Verified and imported activity for {period.toLowerCase()}</p></div><span className="data-badge"><span className="status-dot"/>Database source</span></div>
          <div className="charts-grid"><section className="chart-card card"><div className="panel-heading"><div><h3>Token activity</h3><p>Input and output over time</p></div><button className="subtle-button">Tokens <ChevronDown size={14}/></button></div><EmptyPanel title="Your activity will appear here" icon={Activity} message="Connect a local provider or import usage data to start building your history."/><div className="chart-legend"><span><i className="legend-input"/>Input</span><span><i className="legend-output"/>Output</span></div></section>
            <section className="chart-card card"><div className="panel-heading"><div><h3>Provider mix</h3><p>Share of tracked tokens</p></div><button className="more-button" aria-label="Provider options">···</button></div><EmptyPanel title="No providers connected" icon={Radio} message="Provider usage will be summarized once an integration is available."/><div className="provider-foot"><span><i className="legend-local"/>Local</span><span><i className="legend-cloud"/>Cloud</span></div></section></div>
          <div className="lower-grid"><section className="card lower-card"><div className="panel-heading"><div><h3>Model activity</h3><p>Most used models this period</p></div><button className="text-button" onClick={() => setActive("Models")}>View models <ArrowUpRight size={14}/></button></div><div className="table-head"><span>MODEL</span><span>PROVIDER</span><span>TOKENS</span></div><div className="table-empty">No model activity to show yet</div></section><section className="card lower-card time-card"><div className="panel-heading"><div><h3>Time intelligence</h3><p>Human time and inference, measured separately</p></div><Timer size={16} className="muted"/></div><div className="time-empty"><div><span>ACTIVE WORK</span><b>—</b></div><div><span>AI INFERENCE</span><b>—</b></div></div><button className="method-link" onClick={() => setActive("Time Intelligence")}>How time is measured <ArrowUpRight size={13}/></button></section></div>
          <div className="privacy-note"><span className="privacy-mark"><Command size={15}/></span><span><b>Your data stays yours.</b> Usage is stored locally. No numbers are estimated until you choose an estimation source.</span><button onClick={() => setActive("Providers")}>Explore providers <ArrowUpRight size={14}/></button></div>
        </> : <section className="page-empty card"><div className="page-empty-icon"><PanelsTopLeft size={21}/></div><h2>{active} is ready for your data</h2><p>This view will populate from the local TokenTrack database as integrations and tracking features are connected.</p><button className="primary-button" onClick={() => setActive("Overview")}>Back to overview</button></section>}
        <footer><span>TOKENTRACK <i>·</i> LOCAL-FIRST AI INTELLIGENCE</span><span>DATA ACCURACY: <b>NO USAGE DATA</b></span></footer>
      </div>
    </main>
  </div>;
}
