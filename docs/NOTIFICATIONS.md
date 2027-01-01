# Alerts & Notification Centre

`GET /api/notifications` and `POST /api/notifications/evaluate` run the alert engine with `dedupe_key` deduplication so unchanged conditions do not generate duplicate notifications.

Supported alerts:
- Budget thresholds: `50%`, `75%`, `90%`, `100%` (configurable in Settings).
- Provider connection failures (`IntegrationState.status == "error"`).
- Missing pricing rates for recently recorded usage.
- Unusual token usage spikes (today's tokens > 2x 7-day daily average, minimum 1,000 tokens).

Notifications support `is_read` and `is_dismissed` state updates via `PATCH /api/notifications/{id}`.
