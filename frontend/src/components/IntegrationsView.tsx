"use client";

import { useCallback, useEffect, useState } from "react";
import { Blocks, Code2, FileUp, Terminal, Upload } from "lucide-react";
import {
  commitUsageImport,
  formatTokens,
  loadImportHistory,
  loadUniversalIntegrations,
  previewUsageImport,
  type ImportHistoryItem,
  type ImportPreviewResponse,
  type UniversalIntegration,
} from "@/lib/api";

function shortTime(iso: string | null | undefined): string {
  if (!iso) return "Never";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "—";
  return d.toLocaleString("en-US", { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
}

export function IntegrationsView() {
  const [integrations, setIntegrations] = useState<UniversalIntegration[]>([]);
  const [history, setHistory] = useState<ImportHistoryItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  const [format, setFormat] = useState<"json" | "jsonl" | "csv">("jsonl");
  const [sourceName, setSourceName] = useState("manual-upload.jsonl");
  const [content, setContent] = useState("");
  const [preview, setPreview] = useState<ImportPreviewResponse | null>(null);
  const [importing, setImporting] = useState(false);

  const refresh = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [intRes, histRes] = await Promise.all([loadUniversalIntegrations(), loadImportHistory()]);
      setIntegrations(intRes);
      setHistory(histRes);
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Failed to load integrations.");
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setSourceName(file.name);
    const ext = file.name.split(".").pop()?.toLowerCase();
    if (ext === "json" || ext === "jsonl" || ext === "csv") {
      setFormat(ext);
    }
    setContent(await file.text());
    setPreview(null);
  };

  const handlePreview = async () => {
    if (!content.trim()) return;
    setImporting(true);
    setError(null);
    setNotice(null);
    try {
      setPreview(await previewUsageImport({ format, content, source_name: sourceName }));
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Preview failed.");
    } finally {
      setImporting(false);
    }
  };

  const handleCommit = async () => {
    if (!content.trim()) return;
    setImporting(true);
    setError(null);
    setNotice(null);
    try {
      const res = await commitUsageImport({ format, content, source_name: sourceName });
      setNotice(`Imported ${res.imported_count} event(s) (${res.duplicate_count} duplicates, ${res.invalid_count} invalid).`);
      setPreview(null);
      setContent("");
      await refresh();
    } catch (err: unknown) {
      setError(err instanceof Error ? err.message : "Import failed.");
    } finally {
      setImporting(false);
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
      {notice && (
        <div className="ollama-notice" role="status">
          <span>{notice}</span>
        </div>
      )}

      {/* Integration Registry Cards */}
      <div className="cloud-grid">
        {loading ? (
          <section className="card cloud-card"><div className="table-empty">Loading integrations…</div></section>
        ) : (
          integrations.map((item) => (
            <section className="card cloud-card" key={item.id}>
              <div className="cloud-card-head">
                <div>
                  <h3>{item.name}</h3>
                  <small>{item.integration_type} · {item.documentation_link}</small>
                </div>
                <span className={`ollama-badge ${item.status === "active" ? "tone-ok" : "tone-pending"}`}>{item.status}</span>
              </div>
              <div className="cloud-stats">
                <div><span>EVENTS</span><b>{formatTokens(item.events_collected)}</b></div>
                <div><span>LAST EVENT</span><b>{shortTime(item.last_event_at)}</b></div>
              </div>
              <p className="integration-note">{item.instructions}</p>
            </section>
          ))
        )}
      </div>

      {/* Snippets: SDK, CLI, Proxy */}
      <div className="cloud-grid">
        <section className="card cloud-card">
          <div className="cloud-card-head"><div><h3>Python SDK</h3><small>tokentrack-sdk</small></div><Code2 size={15} className="muted" /></div>
          <pre className="code-snippet">{`from tokentrack_sdk import TokenTrack\ntracker = TokenTrack("http://127.0.0.1:8000")\ntracker.record_usage(provider="openai", model="gpt-4.1", input_tokens=1200, output_tokens=450)`}</pre>
        </section>
        <section className="card cloud-card">
          <div className="cloud-card-head"><div><h3>TokenTrack CLI</h3><small>Terminal diagnostics & imports</small></div><Terminal size={15} className="muted" /></div>
          <pre className="code-snippet">{`tokentrack status\ntokentrack doctor --json\ntokentrack import usage.jsonl --preview`}</pre>
        </section>
        <section className="card cloud-card">
          <div className="cloud-card-head"><div><h3>OpenAI-Compatible Proxy</h3><small>http://127.0.0.1:8000/v1</small></div><Blocks size={15} className="muted" /></div>
          <pre className="code-snippet">{`OPENAI_BASE_URL=http://127.0.0.1:8000/v1\n# Optional attribution headers:\n# X-TokenTrack-Agent: coding-agent\n# X-TokenTrack-Project: my-project`}</pre>
        </section>
      </div>

      {/* Import Management Interface */}
      <section className="card lower-card">
        <div className="panel-heading">
          <div>
            <h3>Import Usage Data (JSON / JSONL / CSV)</h3>
            <p>Validate, deduplicate, and label historical usage as imported telemetry</p>
          </div>
          <FileUp size={16} className="muted" />
        </div>

        <div className="import-controls">
          <select value={format} onChange={(e) => setFormat(e.target.value as "json" | "jsonl" | "csv")} aria-label="Import format">
            <option value="jsonl">JSONL</option>
            <option value="json">JSON</option>
            <option value="csv">CSV</option>
          </select>
          <input value={sourceName} onChange={(e) => setSourceName(e.target.value)} placeholder="Source filename" aria-label="Source filename" />
          <label className="subtle-button" style={{ cursor: "pointer" }}>
            <Upload size={12} /> Choose file
            <input type="file" accept=".json,.jsonl,.csv" onChange={handleFileChange} style={{ display: "none" }} />
          </label>
        </div>

        <textarea
          className="import-textarea"
          rows={5}
          placeholder='Paste JSON, JSONL, or CSV rows (e.g. {"provider":"OpenAI","model":"gpt-4o","input_tokens":100,"output_tokens":50,"started_at":"2026-06-01T10:00:00Z"})'
          value={content}
          onChange={(e) => { setContent(e.target.value); setPreview(null); }}
          aria-label="Import content"
        />

        <div className="import-actions">
          <button className="subtle-button" onClick={handlePreview} disabled={importing || !content.trim()}>Preview import</button>
          <button className="primary-button" style={{ marginTop: 0 }} onClick={handleCommit} disabled={importing || !content.trim()}>Commit import</button>
        </div>

        {preview && (
          <div className="import-preview-box">
            <div>
              <b>Preview:</b> {preview.valid_count} valid · {preview.duplicate_count} duplicates · {preview.invalid_count} invalid (of {preview.total_rows} rows)
            </div>
            {preview.invalid_rows.length > 0 && (
              <ul className="import-errors">
                {preview.invalid_rows.slice(0, 5).map((r) => (
                  <li key={`${r.row}-${r.reason}`}>Row {r.row}: {r.reason}</li>
                ))}
              </ul>
            )}
          </div>
        )}
      </section>

      {/* Import History */}
      <section className="card lower-card">
        <div className="panel-heading">
          <div>
            <h3>Import History</h3>
            <p>Recent file imports recorded in SQLite</p>
          </div>
        </div>
        {history.length === 0 ? (
          <div className="table-empty">No imports recorded yet.</div>
        ) : (
          <div className="ollama-activity-list">
            {history.map((h) => (
              <div className="ollama-activity-row" key={h.id}>
                <div><b>{h.description}</b><small>{shortTime(h.occurred_at)}</small></div>
                <div className="activity-tokens"><span>{h.source_name || h.format || "import"}</span></div>
                <span className="collection-pill">imported</span>
              </div>
            ))}
          </div>
        )}
      </section>
    </div>
  );
}
