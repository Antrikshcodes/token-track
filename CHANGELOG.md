# Changelog

## Unreleased

- Implemented SQLAlchemy entities and the initial Alembic schema migration.
- Added validated usage ingestion, persistent duplicate prevention, retrieval, filtering, and deletion.
- Added database-backed overview, provider, model, project, and daily/weekly/monthly analytics.
- Added historical, Decimal-based cost estimation for explicitly configured rates.
- Connected the overview dashboard to the local API with loading, retryable error, and empty states.
- Added backend unit/integration coverage and frontend API helper tests.
- Established the Phase 1 project structure and local development setup.
- Added a responsive TokenTrack dashboard shell with navigation and a database-backed integration path (empty until data collection is implemented).
- Added a FastAPI health endpoint and SQLite SQLAlchemy foundation.
