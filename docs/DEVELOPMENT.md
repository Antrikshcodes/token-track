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

Run `npm run lint` and `npm run build` in `frontend/`. Run `pytest` in `backend/` after installing its development extras.
