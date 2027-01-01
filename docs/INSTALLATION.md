# Installation Guide

TokenTrack runs locally on **macOS** and **Linux** with a FastAPI + SQLite backend (`127.0.0.1:8000`) and a Next.js dashboard (`http://localhost:3000`).

## Prerequisites

- **Node.js** 20+ and **npm**
- **Python** 3.11+
- Optional: **Ollama** (`ollama.com`) for local model inference

## Quick Setup (macOS & Linux)

```sh
./scripts/setup.sh
./scripts/dev.sh
```

## Manual Setup

### macOS

```sh
brew install node python@3.12
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
pip install -e ../sdk
alembic upgrade head
uvicorn tokentrack.main:app --host 127.0.0.1 --port 8000
```

In a second terminal:

```sh
cd frontend
npm install
npm run dev
```

### Linux (Ubuntu / Debian)

```sh
sudo apt-get update && sudo apt-get install -y python3-venv python3-pip nodejs npm
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -e '.[dev]'
pip install -e ../sdk
alembic upgrade head
uvicorn tokentrack.main:app --host 127.0.0.1 --port 8000
```

In a second terminal:

```sh
cd frontend
npm install
npm run dev
```

## Troubleshooting

- **Database errors**: Run `alembic upgrade head` inside `backend/`.
- **Ollama disconnected**: Ensure `ollama serve` is running on `http://127.0.0.1:11434`.
- **Port in use**: Change `TOKENTRACK_API_PORT` or pass `--port` to `uvicorn`.
