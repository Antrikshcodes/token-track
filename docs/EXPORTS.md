# Data Export & Reporting

`GET /api/exports/{dataset}?format=csv|json` exports data from SQLite without exposing any credentials or secrets.

Supported datasets: `usage_events`, `providers`, `models`, `projects`, `agents`, `sessions`, `budgets`, `notifications`.

Optional filters for `usage_events`: `start_at`, `end_at`, `provider`, `model`, `agent`, `project_id`, `tracking_source`, and `accuracy_status`. Original ISO-8601 timestamps and `accuracy_status` labels are preserved.
