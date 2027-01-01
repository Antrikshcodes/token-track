# Advanced Analytics

`GET /api/analytics/advanced` provides comprehensive usage and cost intelligence over preset (`today`, `yesterday`, `7d`, `30d`, `90d`, `this_month`, `prev_month`, `all`) or `custom` UTC date ranges.

- **Verified vs Estimated Costs**: Verified costs come strictly from `accuracy_status="verified"` events with matching `CostRate` records; imported/estimated events are totaled separately. Unknown pricing is never counted as zero.
- **Growth Comparisons**: Compares tokens, requests, and USD costs against the immediately preceding window of equal duration.
- **Breakdowns**: Includes daily, weekly, monthly, and hourly trends, most frequently used models, highest-cost models, and provider/project/agent/session summaries.
