"use client";

import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  Bot,
  BriefcaseBusiness,
  Clock,
  Pause,
  Play,
  Plus,
  Square,
  Timer,
} from "lucide-react";
import {
  createAgent,
  createProject,
  endSession,
  formatCosts,
  formatSeconds,
  formatTokens,
  loadActivities,
  loadAgents,
  loadProjects,
  loadSessions,
  loadTimeIntelligence,
  pauseSession,
  resumeSession,
  startSession,
  updateProjectStatus,
  type ActivityFeedItem,
  type AgentSummary,
  type ProjectSummary,
  type SessionSummary,
  type TimeIntelligenceData,
} from "@/lib/api";

function shortTime(iso: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleString("en-US", { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
}

export function AgentsView() {
  const [agents, setAgents] = useState<AgentSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [name, setName] = useState("");
  const [agentType, setAgentType] = useState("coding");
  const [provider, setProvider] = useState("");
  const [description, setDescription] = useState("");

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setAgents(await loadAgents());
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load agents.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    setError(null);
    try {
      await createAgent({
        name: name.trim(),
        agent_type: agentType,
        provider: provider.trim() || undefined,
        description: description.trim() || undefined,
      });
      setName("");
      setProvider("");
      setDescription("");
      setShowCreate(false);
      await refresh();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not create agent.");
    }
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
        <span className="data-badge"><Bot size={12} /> {agents.length} registered agents</span>
        <button className="subtle-button" onClick={() => setShowCreate((v) => !v)}>
          <Plus size={12} /> {showCreate ? "Cancel" : "Register agent"}
        </button>
      </div>

      {showCreate && (
        <form className="card phase5-form" onSubmit={handleCreate}>
          <input placeholder="Agent name (e.g. Claude Code)" value={name} onChange={(e) => setName(e.target.value)} required />
          <select value={agentType} onChange={(e) => setAgentType(e.target.value)}>
            <option value="coding">Coding agent</option>
            <option value="research">Research agent</option>
            <option value="chat">Chat assistant</option>
            <option value="cli">CLI agent</option>
            <option value="autonomous">Autonomous agent</option>
            <option value="custom">Custom</option>
          </select>
          <input placeholder="Provider (optional, e.g. Anthropic)" value={provider} onChange={(e) => setProvider(e.target.value)} />
          <input placeholder="Description (optional)" value={description} onChange={(e) => setDescription(e.target.value)} />
          <button className="primary-button" type="submit" style={{ marginTop: 0 }}>Create agent</button>
        </form>
      )}

      <section className="card lower-card">
        {loading ? (
          <div className="table-empty">Loading registered agents…</div>
        ) : agents.length === 0 ? (
          <div className="table-empty">No agents registered yet. Register an agent or send an event with an agent name.</div>
        ) : (
          <div className="ollama-table">
            <div className="ollama-model-head">
              <span>AGENT</span>
              <span>PROVIDER / MODELS</span>
              <span>TOKENS</span>
              <span>REQS</span>
              <span>EST. COST / LAST ACTIVE</span>
            </div>
            {agents.map((ag) => (
              <div className="ollama-model-row" key={ag.id}>
                <div className="ollama-model-name">
                  <b>{ag.name}</b>
                  <span className="model-state">{ag.agent_type}</span>
                </div>
                <span className="mono-muted">
                  {ag.provider || "—"} {ag.associated_models.length ? `· ${ag.associated_models.slice(0, 2).join(", ")}` : ""}
                </span>
                <span className="mono-val">{formatTokens(ag.total_tokens)}</span>
                <span className="mono-val">{formatTokens(ag.total_requests)}</span>
                <span className="mono-val">{formatCosts(ag.estimated_costs)} · {shortTime(ag.last_active_at)}</span>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

export function ProjectsView() {
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [showCreate, setShowCreate] = useState(false);
  const [name, setName] = useState("");
  const [description, setDescription] = useState("");

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setProjects(await loadProjects());
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load projects.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const handleCreate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!name.trim()) return;
    setError(null);
    try {
      await createProject({ name: name.trim(), description: description.trim() || undefined });
      setName("");
      setDescription("");
      setShowCreate(false);
      await refresh();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Could not create project.");
    }
  };

  const toggleArchive = async (proj: ProjectSummary) => {
    if (proj.id === null) return;
    await updateProjectStatus(proj.id, proj.status === "archived" ? "active" : "archived");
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
        <span className="data-badge"><BriefcaseBusiness size={12} /> {projects.length} project scopes</span>
        <button className="subtle-button" onClick={() => setShowCreate((v) => !v)}>
          <Plus size={12} /> {showCreate ? "Cancel" : "New project"}
        </button>
      </div>

      {showCreate && (
        <form className="card phase5-form" onSubmit={handleCreate}>
          <input placeholder="Project name" value={name} onChange={(e) => setName(e.target.value)} required />
          <input placeholder="Description (optional)" value={description} onChange={(e) => setDescription(e.target.value)} />
          <button className="primary-button" type="submit" style={{ marginTop: 0 }}>Create project</button>
        </form>
      )}

      {loading ? (
        <section className="card lower-card"><div className="table-empty">Loading projects…</div></section>
      ) : projects.length === 0 ? (
        <section className="card lower-card"><div className="table-empty">No projects created yet. Create a project to organize sessions and token spend.</div></section>
      ) : (
        <div className="cloud-grid">
          {projects.map((proj) => (
            <section className="card cloud-card" key={proj.project_identifier}>
              <div className="cloud-card-head">
                <div>
                  <h3>{proj.name}</h3>
                  <small>{proj.description || proj.project_identifier}</small>
                </div>
                <span className={`ollama-badge ${proj.status === "archived" ? "tone-off" : "tone-ok"}`}>{proj.status}</span>
              </div>
              <div className="cloud-stats">
                <div><span>TOKENS</span><b>{formatTokens(proj.total_tokens)}</b></div>
                <div><span>REQUESTS</span><b>{formatTokens(proj.total_requests)}</b></div>
                <div><span>SESSIONS</span><b>{formatTokens(proj.session_count)}</b></div>
                <div><span>ACTIVE TIME</span><b>{formatSeconds(proj.active_duration_seconds)}</b></div>
              </div>
              <div className="cloud-cred-row">
                <span>Cost: {formatCosts(proj.estimated_costs)} · Agents: {proj.associated_agents.length ? proj.associated_agents.join(", ") : "None"}</span>
                {proj.id !== null && (
                  <button className="text-button" onClick={() => toggleArchive(proj)}>
                    {proj.status === "archived" ? "Restore" : "Archive"}
                  </button>
                )}
              </div>
            </section>
          ))}
        </div>
      )}
    </div>
  );
}

export function SessionsView() {
  const [sessions, setSessions] = useState<SessionSummary[]>([]);
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [agents, setAgents] = useState<AgentSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [sessionName, setSessionName] = useState("");
  const [projectId, setProjectId] = useState<string>("");
  const [agentId, setAgentId] = useState<string>("");

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [sessRes, projRes, agRes] = await Promise.all([loadSessions(), loadProjects(), loadAgents()]);
      setSessions(sessRes.items);
      setProjects(projRes.filter((p) => p.id !== null));
      setAgents(agRes);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load sessions.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const handleStart = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    try {
      await startSession({
        session_name: sessionName.trim() || undefined,
        project_id: projectId ? Number(projectId) : undefined,
        agent_id: agentId ? Number(agentId) : undefined,
      });
      setSessionName("");
      await refresh();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to start session.");
    }
  };

  const handleAction = async (id: number, action: "pause" | "resume" | "end") => {
    if (action === "pause") await pauseSession(id);
    else if (action === "resume") await resumeSession(id);
    else await endSession(id);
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

      <form className="card phase5-form" onSubmit={handleStart}>
        <input placeholder="Session name (e.g. Refactor auth flow)" value={sessionName} onChange={(e) => setSessionName(e.target.value)} />
        <select value={projectId} onChange={(e) => setProjectId(e.target.value)}>
          <option value="">Unassigned project</option>
          {projects.map((p) => <option key={p.id!} value={p.id!}>{p.name}</option>)}
        </select>
        <select value={agentId} onChange={(e) => setAgentId(e.target.value)}>
          <option value="">No agent</option>
          {agents.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
        </select>
        <button className="primary-button" type="submit" style={{ marginTop: 0 }}>Start session</button>
      </form>

      <section className="card lower-card">
        {loading ? (
          <div className="table-empty">Loading AI sessions…</div>
        ) : sessions.length === 0 ? (
          <div className="table-empty">No sessions recorded yet. Start a session above to track active duration, tokens, and costs.</div>
        ) : (
          <div className="ollama-table">
            <div className="ollama-model-head">
              <span>SESSION</span>
              <span>PROJECT / AGENT</span>
              <span>ACTIVE / ELAPSED</span>
              <span>TOKENS</span>
              <span>CONTROLS</span>
            </div>
            {sessions.map((s) => (
              <div className="ollama-model-row" key={s.id}>
                <div className="ollama-model-name">
                  <b>{s.session_name || s.session_identifier}</b>
                  <span className={`model-state ${s.status === "active" ? "installed" : ""}`}>{s.status}</span>
                </div>
                <span className="mono-muted">{s.project_name || "Unassigned"} · {s.agent_name || "—"}</span>
                <span className="mono-val">{formatSeconds(s.active_duration_seconds)} / {formatSeconds(s.elapsed_duration_seconds)}</span>
                <span className="mono-val">{formatTokens(s.total_tokens)} · {formatCosts(s.estimated_costs)}</span>
                <div className="session-controls">
                  {s.status === "active" && (
                    <button className="subtle-button" onClick={() => handleAction(s.id, "pause")} aria-label={`Pause ${s.session_name}`}>
                      <Pause size={11} /> Pause
                    </button>
                  )}
                  {s.status === "paused" && (
                    <button className="subtle-button" onClick={() => handleAction(s.id, "resume")} aria-label={`Resume ${s.session_name}`}>
                      <Play size={11} /> Resume
                    </button>
                  )}
                  {s.status !== "completed" && (
                    <button className="subtle-button" onClick={() => handleAction(s.id, "end")} aria-label={`End ${s.session_name}`}>
                      <Square size={11} /> End
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}

export function TimeAndActivityView({ period }: { period: string }) {
  const [timeData, setTimeData] = useState<TimeIntelligenceData | null>(null);
  const [activities, setActivities] = useState<ActivityFeedItem[]>([]);
  const [eventTypeFilter, setEventTypeFilter] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [tRes, aRes] = await Promise.all([
        loadTimeIntelligence(period),
        loadActivities({ event_type: eventTypeFilter || undefined, limit: 30 }),
      ]);
      setTimeData(tRes);
      setActivities(aRes.items);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load time intelligence.");
    } finally {
      setLoading(false);
    }
  }, [period, eventTypeFilter]);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const sum = timeData?.summary;

  return (
    <div className="phase5-stack">
      {error && (
        <div className="api-alert" role="alert">
          <span>{error}</span>
          <button onClick={refresh}>Retry</button>
        </div>
      )}

      <div className="ollama-metrics-grid">
        <div className="metric card">
          <div className="metric-head"><span>Observed active time</span><div className="metric-icon"><Timer size={15} /></div></div>
          <div className="metric-value">{loading ? "···" : formatSeconds(sum?.total_observed_active_seconds)}</div>
          <div className="metric-note"><span className="note-dot" />Excludes paused intervals</div>
        </div>
        <div className="metric card">
          <div className="metric-head"><span>Total elapsed time</span><div className="metric-icon"><Clock size={15} /></div></div>
          <div className="metric-value">{loading ? "···" : formatSeconds(sum?.total_elapsed_duration_seconds)}</div>
          <div className="metric-note"><span className="note-dot" />{formatTokens(sum?.session_count ?? 0)} sessions</div>
        </div>
        <div className="metric card">
          <div className="metric-head"><span>Avg session duration</span><div className="metric-icon"><Timer size={15} /></div></div>
          <div className="metric-value">{loading ? "···" : formatSeconds(sum?.average_active_duration_seconds)}</div>
          <div className="metric-note"><span className="note-dot" />Observed active avg</div>
        </div>
        <div className="metric card">
          <div className="metric-head"><span>Tokens / session</span><div className="metric-icon"><Activity size={15} /></div></div>
          <div className="metric-value">{loading ? "···" : formatTokens(Math.round(sum?.tokens_per_session ?? 0))}</div>
          <div className="metric-note"><span className="note-dot" />{sum?.average_requests_per_session ?? 0} reqs / session</div>
        </div>
        <div className="metric card">
          <div className="metric-head"><span>Tokens / active hr</span><div className="metric-icon"><Activity size={15} /></div></div>
          <div className="metric-value">{loading ? "···" : sum?.tokens_per_active_hour != null ? formatTokens(Math.round(sum.tokens_per_active_hour)) : "—"}</div>
          <div className="metric-note"><span className="note-dot" />Measured rate only</div>
        </div>
      </div>

      {/* Activity Timeline */}
      <section className="card lower-card">
        <div className="panel-heading">
          <div>
            <h3>Activity Timeline</h3>
            <p>Chronological feed of sessions, projects, agents, and usage events</p>
          </div>
          <select
            className="subtle-button"
            value={eventTypeFilter}
            onChange={(e) => setEventTypeFilter(e.target.value)}
            aria-label="Filter activity type"
          >
            <option value="">All activities</option>
            <option value="session_started">Session started</option>
            <option value="session_paused">Session paused</option>
            <option value="session_resumed">Session resumed</option>
            <option value="session_ended">Session ended</option>
            <option value="project_assigned">Project assigned</option>
            <option value="usage_event_recorded">Usage recorded</option>
          </select>
        </div>

        {loading ? (
          <div className="table-empty">Loading activity timeline…</div>
        ) : activities.length === 0 ? (
          <div className="table-empty">No activity events recorded for this filter yet.</div>
        ) : (
          <div className="ollama-activity-list">
            {activities.map((item) => (
              <div className="ollama-activity-row" key={item.id}>
                <div>
                  <b>{item.description || item.event_type}</b>
                  <small>
                    {shortTime(item.occurred_at)}
                    {item.project_name ? ` · ${item.project_name}` : ""}
                    {item.agent_name ? ` · ${item.agent_name}` : ""}
                  </small>
                </div>
                <div className="activity-tokens">
                  <span>{item.provider_name || item.session_name || "Workflow"}</span>
                  {item.duration_seconds !== null && <small>{formatSeconds(item.duration_seconds)}</small>}
                </div>
                <span className="collection-pill">{item.event_type}</span>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
