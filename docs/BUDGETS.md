# Budget Management

TokenTrack budgets track spending against explicit `CostRate` records over `daily`, `weekly`, `monthly`, or `custom` UTC periods, with optional `provider_id`, `project_id`, `model_id`, and `agent_id` restrictions.

- **Remaining & Percentage**: Computed from actual priced events in the active period window.
- **Projections**: Linearly extrapolated from observed spending and elapsed window time when at least 60 seconds have elapsed and priced events exist. Projections are explicitly labeled `is_projection_estimated: true`.
- **Incomplete Cost Coverage**: Events lacking a matching `CostRate` are counted in `unpriced_events` and flagged with `incomplete_cost_coverage: true` rather than being treated as zero cost.
- **Non-blocking**: Exceeding a budget triggers alerts only; TokenTrack never blocks upstream API requests.
