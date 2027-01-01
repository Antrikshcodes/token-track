# Changelog

## [1.0.0] — MVP Release

### Phase 8 — MVP Stabilization & Launch
- Hardened CSV exports against formula injection and enforced `0700` permissions on the local credential directory.
- Enabled SQLite `PRAGMA foreign_keys=ON` and `PRAGMA journal_mode=WAL` in `database.py`.
- Eliminated N+1 `CostRate` queries in advanced analytics and budget evaluation via `RateLookup`.
- Added `./scripts/setup.sh` and `./scripts/dev.sh` for one-command local installation and startup.
- Polished keyboard accessibility and responsive layouts, added `CONTRIBUTING.md`, and updated `docs/INSTALLATION.md` for macOS and Linux.

### Phase 7 — Advanced Analytics, Budget Management & Product Experience
- Added `budgets`, `notifications`, and `user_settings` tables in Alembic migration `0004_phase7_budgets_alerts_settings`.
- Added advanced analytics engine (`/api/analytics/advanced`) with preset/custom date ranges, verified vs estimated cost separation, growth comparisons, hourly/daily/weekly/monthly trends, and top models.
- Added budget management (`/api/budgets`) with daily/weekly/monthly/custom periods, optional restrictions, projections, and incomplete cost coverage flags.
- Added deduplicated alert & notification centre (`/api/notifications`) for budget thresholds, provider errors, missing pricing, and unusual usage spikes.
- Added CSV & JSON data export (`/api/exports/{dataset}`) and persistent user preferences (`/api/settings`, `/api/settings/clear-usage`).
- Added **Analytics**, **Budgets**, **Notifications**, **Reports**, and **Settings** views in the dashboard.
- Added Phase 7 backend & frontend tests and documentation (`docs/ANALYTICS.md`, `docs/BUDGETS.md`, `docs/NOTIFICATIONS.md`, `docs/EXPORTS.md`, `docs/SETTINGS.md`).

### Phase 6 — Universal Capture & Developer Tool Integrations
- Added official Python SDK (`sdk/tokentrack_sdk`) with single-event and batch submission, project resolution, idempotency, and bounded retries.
- Added `tokentrack` CLI (`status`, `usage`, `providers`, `agents`, `projects`, `sessions`, `doctor`, `import`) with `--json` output and safe diagnostics.
- Added OpenAI-compatible local proxy (`/v1/chat/completions`, `/v1/models`) with streaming telemetry, attribution headers, payload size limits, and upstream SSRF host allowlisting.
- Added JSON/JSONL/CSV import preview, validation, deduplication, and commit endpoints (`/api/imports/*`), labeling all imported records as `imported`.
- Added central integration registry (`/api/integrations`) and batch ingestion (`/api/usage/events/batch`).
- Added **Integrations** dashboard view with integration cards, SDK/CLI/Proxy snippets, import management UI, and import history.
- Added documentation in `docs/SDK.md`, `docs/CLI.md`, `docs/PROXY.md`, and `docs/IMPORTS.md`.

### Phase 5 — AI Agent & Time Intelligence
- Extended `agents`, `projects`, `sessions`, and `activity_events` in Alembic migration `0003_agent_time_intelligence`.
- Added agent registry CRUD and per-agent token, request, model, project, and cost analytics (`/api/agents`, `/api/analytics/agents`).
- Added project management, assignment, archiving, and non-destructive deletion preserving historical usage (`/api/projects`, `/api/projects/{id}/assign`).
- Added AI session lifecycle (`start`, `pause`, `resume`, `end`) distinguishing elapsed duration from observed active duration (`/api/sessions/*`, `/api/analytics/sessions`).
- Added chronological activity event recording with deduplication and filtering (`/api/activity`) plus the Time Intelligence engine (`/api/analytics/time`).
- Added dedicated dashboard views for **Agents**, **Projects**, **Sessions**, and **Time Intelligence & Activity Timeline**.

### Phase 4 — Cloud AI Provider Integrations
- Added reusable provider adapter framework (`tokentrack.integrations.base`, `registry`, `collector`) normalizing cloud usage into `UsageEventCreate`.
- Implemented **OpenAI** adapter (`/v1/models`, `/v1/chat/completions`, `/v1/responses`, sync & SSE `include_usage` streaming, cached & reasoning token tracking).
- Implemented **Anthropic** adapter (`/v1/models`, `/v1/messages`, sync & SSE streaming, `cache_read_input_tokens` & `cache_creation_input_tokens` metadata).
- Implemented **Google Gemini** adapter (`/v1beta/models`, `:generateContent`, `:streamGenerateContent?alt=sse`, `cachedContentTokenCount` & `thoughtsTokenCount`).
- Added `CredentialManager` supporting environment variables and a `0600` local credential store with strict key masking and zero secret exposure in API responses.
- Added `/api/providers/*` endpoints and `/api/analytics/unified` for cross-provider totals, cached token analytics, average duration, and explicit cost breakdowns.
- Extended the dashboard `Providers` view with `ProvidersHub` (unified analytics, provider comparison, and OpenAI/Anthropic/Gemini connection & credential panels).
- Added mocked backend and frontend integration test suites for all three cloud providers.

### Phase 3 — Ollama Integration
- Added local Ollama HTTP client (`tokentrack.ollama.client`) with configurable host/port (`127.0.0.1:11434` default), timeouts, and offline/error state handling.
- Added `OllamaConnectionMonitor` with health-check caching, automatic offline-to-online recovery detection, and FastAPI lifespan background monitoring.
- Added model discovery and registry synchronization (`GET /api/tags` -> `models` table) with Alembic migration `0002_ollama_integration`, preserving historical usage when models are removed.
- Added real telemetry parsing (`prompt_eval_count`, `eval_count`, nanosecond-to-millisecond duration conversion) and streaming NDJSON collection (`StreamingTelemetryCollector`) emitting one deduplicated event per request.
- Exposed `/api/ollama/status`, `/test`, `/models`, `/sync`, `/usage`, `/activity`, `/generate`, and `/chat` endpoints.
- Integrated Ollama connection panel, usage overview, model analytics, and recent activity into the TokenTrack dashboard (`Providers` view and live status indicator).
- Added mocked backend and frontend test suites for Ollama connection, discovery, telemetry, streaming, deduplication, and UI states.

### Phase 2 & Phase 1
- Implemented SQLAlchemy entities and the initial Alembic schema migration.
- Added validated usage ingestion, persistent duplicate prevention, retrieval, filtering, and deletion.
- Added database-backed overview, provider, model, project, and daily/weekly/monthly analytics.
- Added historical, Decimal-based cost estimation for explicitly configured rates.
- Connected the overview dashboard to the local API with loading, retryable error, and empty states.
- Added backend unit/integration coverage and frontend API helper tests.
- Established the Phase 1 project structure and local development setup.
- Added a responsive TokenTrack dashboard shell with navigation and a database-backed integration path (empty until data collection is implemented).
- Added a FastAPI health endpoint and SQLite SQLAlchemy foundation.
