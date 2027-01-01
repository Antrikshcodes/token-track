# Changelog

## Unreleased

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
