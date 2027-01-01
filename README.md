# TokenTrack

**Your entire AI usage. One intelligence dashboard.**

TokenTrack is a local-first dashboard for understanding AI usage across local and cloud tools. The browser app is designed to pair with an independent Python service and a local SQLite database. Usage is only shown when a supported integration supplies it; estimates and imported data will be identified separately.

## Current status

Phase 1 established the application shell. Phase 2 added the SQLite schema, Alembic migrations, universal usage event validation and ingestion, deduplication, analytics, configurable costs, and a dashboard API client. Phase 3 added local **Ollama integration**. Phase 4 added **multi-provider cloud AI integrations** (OpenAI, Anthropic, and Google Gemini). Phase 5 added **AI Agent, Project, Session, Activity Timeline, and Time Intelligence** tracking. Phase 6 added **Universal Capture & Developer Tool Integrations** (`tokentrack-sdk`, `tokentrack` CLI, OpenAI-compatible proxy, JSON/JSONL/CSV imports). Phase 7 adds **Advanced Analytics, Budget Management, Alert & Notification Centre, CSV/JSON Exports, and Persistent Settings**. With a fresh database and no events, the dashboard reports zero activity and shows empty states.

## Development

Requirements: Node.js 20+, npm, and Python 3.11+.

```sh
cd frontend
npm install
npm run dev
```

In another terminal:

```sh
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
uvicorn tokentrack.main:app --reload
```

Before using event endpoints, run `alembic upgrade head` from `backend/`.

Run checks with `pytest` in `backend/` and `npm test` in `frontend/`.

The frontend runs at `http://localhost:3000`; the backend health endpoint is `http://127.0.0.1:8000/api/health`.

See [docs/DATABASE.md](docs/DATABASE.md) for the schema and migration process, [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for event and deduplication semantics, and [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) for API examples.

## Project structure

- `frontend/`: Next.js dashboard
- `backend/`: Python API and local database foundation
- `docs/`: architecture and development notes
- `scripts/`: local setup helpers

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the initial architecture and [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) for workflows.
