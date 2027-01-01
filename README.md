# TokenTrack

**Your entire AI usage. One intelligence dashboard.**

TokenTrack is a local-first dashboard for understanding AI usage across local and cloud tools. The browser app is designed to pair with an independent Python service and a local SQLite database. Usage is only shown when a supported integration supplies it; estimates and imported data will be identified separately.

## Phase 1 status

The initial foundation includes a responsive dashboard shell, navigation, a dark visual system, a FastAPI health endpoint, and a SQLite/SQLAlchemy connection setup. The dashboard currently shows an honest empty state because no collection integrations or usage records have been configured yet.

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

The frontend runs at `http://localhost:3000`; the backend health endpoint is `http://127.0.0.1:8000/api/health`.

## Project structure

- `frontend/`: Next.js dashboard
- `backend/`: Python API and local database foundation
- `docs/`: architecture and development notes
- `scripts/`: local setup helpers

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the initial architecture and [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) for workflows.
