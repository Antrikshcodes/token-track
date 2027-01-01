# Usage Imports (JSON, JSONL, CSV)

TokenTrack supports importing historical usage from **JSON**, **JSONL**, and **CSV** files via the dashboard **Integrations** tab, `tokentrack import`, or `POST /api/imports/preview` & `POST /api/imports/commit`.

## Supported Fields

- Required: `provider`, `model`, `started_at` (or `timestamp`)
- Optional: `input_tokens`, `output_tokens`, `cached_tokens`, `reasoning_tokens`, `total_tokens`, `inference_duration_ms`, `completed_at`, `agent`, `project` / `project_id`, `session_id`, `event_id`, `source`

## Accuracy & Deduplication

- All imported records are labeled `accuracy_status="imported"`—they are never presented as verified live telemetry.
- Previews report valid, invalid (with row numbers and reasons), and duplicate counts before anything is written to SQLite.
