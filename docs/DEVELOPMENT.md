# Development

## Prerequisites

- Node.js 20 or newer and npm
- Python 3.11 or newer

## Run the app

Start the API in `backend/` with `uvicorn tokentrack.main:app --reload`. Start the dashboard in `frontend/` with `npm run dev`. Run `alembic upgrade head` from `backend/` before using event endpoints.

## Usage API

`POST /api/usage/events` accepts a timezone-aware event with provider and model names, nullable token counts, tracking source, and accuracy status. Verified records require input and output counts. It returns 201 on insert and 409 for a duplicate. `GET /api/usage/events` supports provider, model, project/session ID, UTC date range, order, limit, and offset. A record can be read or deleted at `/api/usage/events/{event_id}`.

Analytics endpoints are `/api/analytics/overview`, `/providers`, `/models`, `/daily`, `/weekly`, `/monthly`, `/projects`, and `/costs`. They accept optional timezone-aware `start_at` and `end_at` parameters. Token aggregates execute in SQL rather than loading the full event history in Python.

Configure a pricing record with `POST /api/cost-rates`; send provider, optional model, input/output prices per million, optional cached input price, currency, and timezone-aware effective dates. `GET /api/cost-rates` lists configured rates. `GET /api/costs/events/{event_id}` estimates one event using the matching historical rate. `/api/analytics/costs` returns totals by currency, provider, and model plus an unpriced event count. With no applicable configured rate it reports `unpriced`; no provider prices are assumed.

Example ingestion:

```sh
curl -X POST http://127.0.0.1:8000/api/usage/events \
  -H 'Content-Type: application/json' \
  -d '{"provider":"Ollama","model":"qwen-local","input_tokens":120,"output_tokens":80,"started_at":"2026-05-01T10:00:00Z","tracking_source":"ollama_api","accuracy_status":"verified"}'
```

Add schema revisions with `alembic revision -m "describe change"`, implement upgrade and downgrade operations, and test against an isolated SQLite database. Do not rewrite an applied migration.

## Quality checks

Run `npm run lint`, `npm run build`, and `npm test` in `frontend/`. Run `pytest` in `backend/` after installing its development extras (`pip install -e '.[dev]'`). All Ollama backend and frontend tests use mocked HTTP responses and do not require a live Ollama server.

## Ollama API endpoints

- `GET /api/ollama/status` — cached or refreshed (`?refresh=true`) connection health and sync state
- `POST /api/ollama/test` — test connection to default or custom host/port
- `GET /api/ollama/models` — list discovered Ollama models (`?sync=true`, `?include_removed=true`)
- `POST /api/ollama/sync` — synchronize installed models from Ollama `/api/tags`
- `GET /api/ollama/usage` — Ollama usage overview and per-model analytics
- `GET /api/ollama/activity` — recent instrumented Ollama requests
- `POST /api/ollama/generate` & `POST /api/ollama/chat` — instrumented local generation/chat proxy (supports `stream: true|false`)

## Cloud Provider API endpoints

- `GET /api/providers` — list OpenAI, Anthropic, and Google Gemini status, masked credentials, and collection counts
- `POST /api/providers/{provider_id}/configure` — save or clear a provider API key in the local `0600` credential store
- `POST /api/providers/{provider_id}/test` — test connectivity and credentials against the provider API
- `GET /api/providers/{provider_id}/models` & `POST /api/providers/{provider_id}/sync` — list/sync provider models
- `POST /api/providers/{provider_id}/invoke` — instrumented sync/streaming request proxy recording one deduplicated `UsageEvent`
- `GET /api/analytics/unified` — cross-provider totals, cached tokens, average duration, provider comparison, and cost breakdown

## Phase 5 Productivity API endpoints

- `GET /api/agents`, `POST /api/agents`, `PATCH /api/agents/{agent_id}`, `GET /api/analytics/agents`
- `GET /api/projects`, `POST /api/projects`, `PATCH /api/projects/{project_id}`, `DELETE /api/projects/{project_id}`, `POST /api/projects/{project_id}/assign`
- `GET /api/sessions`, `POST /api/sessions/start`, `POST /api/sessions/{id}/pause`, `POST /api/sessions/{id}/resume`, `POST /api/sessions/{id}/end`, `GET /api/analytics/sessions`
- `GET /api/activity` — paginated chronological activity feed with project/agent/provider/session/type filters
- `GET /api/analytics/time` — observed active vs elapsed durations, hourly/daily distribution, and project/agent comparisons

## Phase 6 Universal Capture endpoints

- `POST /api/usage/events/batch` — batch event ingestion (used by `tokentrack-sdk`)
- `GET /api/integrations` — central universal capture integration registry
- `POST /api/imports/preview`, `POST /api/imports/commit`, `GET /api/imports/history` — JSON/JSONL/CSV import pipeline
- `POST /v1/chat/completions`, `GET /v1/models` — OpenAI-compatible local proxy (see [PROXY.md](PROXY.md))

## Phase 7 Analytics, Budgets, Alerts, Exports & Settings

- `GET /api/analytics/advanced` — preset/custom date range analytics, growth comparisons, verified vs estimated costs
- `GET /api/budgets`, `POST /api/budgets`, `PATCH /api/budgets/{id}`, `DELETE /api/budgets/{id}`
- `GET /api/notifications`, `POST /api/notifications/evaluate`, `PATCH /api/notifications/{id}`
- `GET /api/exports/{dataset}?format=csv|json`
- `GET /api/settings`, `PATCH /api/settings`, `POST /api/settings/clear-usage`
