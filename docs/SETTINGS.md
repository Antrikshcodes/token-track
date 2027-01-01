# Settings & Preferences

`GET /api/settings` and `PATCH /api/settings` persist user preferences in the `user_settings` SQLite table across restarts.

Sections:
- **General**: `display_name`, `currency`, `timezone`, `date_format`, `number_format`
- **Usage & Pricing**: `default_currency`, `cost_calculation_mode`, `unknown_pricing_display`
- **Privacy**: `retention_days` and `POST /api/settings/clear-usage` (requires explicit `{"confirm": true}`)
- **Notifications**: `budget_thresholds`, `unusual_usage_alerts`, `provider_error_notifications`, `missing_pricing_alerts`
- **Dashboard**: `default_date_range`, `visible_widgets`, `chart_presentation`
