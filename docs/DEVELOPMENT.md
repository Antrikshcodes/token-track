# Development

## Prerequisites

- Node.js 20 or newer and npm
- Python 3.11 or newer

## Run the app

Start the API in `backend/` with `uvicorn tokentrack.main:app --reload`. Start the dashboard in `frontend/` with `npm run dev`. The API currently exposes `/api/health` and reports whether the SQLite connection is ready.

## Quality checks

Run `npm run lint` and `npm run build` in `frontend/`. Run `pytest` in `backend/` after installing its development extras.
