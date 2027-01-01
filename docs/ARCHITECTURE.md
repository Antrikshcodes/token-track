# Architecture

TokenTrack uses a browser dashboard and a separately runnable Python service. The browser is a client and is not required for the collector to operate. SQLite is the local source of truth. Provider adapters send normalized events through `UsageEventCreate`; the service records source and verified, estimated, imported, or unavailable accuracy status.

```text
Next.js dashboard ── localhost HTTP ── FastAPI service ── SQLite
                                         ├── SQLAlchemy event, cost, and time intelligence services
                                         ├── Ollama integration (client, monitor, discovery, telemetry)
                                         ├── Cloud integrations (OpenAI, Anthropic, Gemini adapters)
                                         ├── Productivity services (agents, projects, sessions, activity)
                                         ├── Universal capture (Python SDK, CLI, OpenAI proxy, JSON/JSONL/CSV imports)
                                         └── Phase 7 intelligence (advanced analytics, budgets, alerts, exports, settings)
```

The repository keeps frontend and backend in sibling directories to allow independent tooling and releases. The API binds to loopback and accepts browser requests only from local dashboard origins. Alembic owns schema changes; application startup does not mutate the schema.

## Event identity and totals

When a source supplies an event ID, the service hashes provider plus that source ID for idempotency. Otherwise it hashes normalized provider/model/agent/project/session, token fields, timestamps, source, and accuracy status. A unique database constraint is the final duplicate guard. Conflicting replays return HTTP 409 and preserve the original event.

Input and output form the total when both are known and a source total is absent. Cached and reasoning counts remain separate subsets and are never added again. A verified record missing input or output is rejected; non-verified sources can preserve unknown counts as null.

## Cost methodology

Cost estimates use the rate active at event completion (or start when completion is absent). The formula is `(uncached input × input rate + cached input × cached rate + output × output rate) / 1,000,000`. If a cached rate is absent, the input rate applies to cached tokens. Missing prices or token counts yields `unpriced`, not zero. Rates are user-configured; no provider price catalogue is bundled.
