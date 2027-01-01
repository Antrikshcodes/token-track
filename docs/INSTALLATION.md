# Local installation

TokenTrack is being built for macOS as a local browser dashboard with an independent Python service. Phase 1 is a developer scaffold; automatic login startup and collector controls are planned for the background collector phase.

## Prerequisites

Install Node.js 20+, npm, and Python 3.11+.

## Start the API

```sh
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
uvicorn tokentrack.main:app --reload --host 127.0.0.1 --port 8000
```

## Start the dashboard

In a second terminal:

```sh
cd frontend
npm install
npm run dev
```

Visit `http://localhost:3000`. The API health endpoint is `http://127.0.0.1:8000/api/health`.
