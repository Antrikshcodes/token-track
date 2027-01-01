"""Persistent user preferences and privacy/data management."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.orm import Session as DbSession

from tokentrack.models import ActivityEvent, UsageEvent, UserSettings

DEFAULT_PREFERENCES: dict[str, Any] = {
    "general": {
        "display_name": "Local workspace",
        "currency": "USD",
        "timezone": "UTC",
        "date_format": "YYYY-MM-DD",
        "number_format": "en-US",
    },
    "usage_pricing": {
        "default_currency": "USD",
        "cost_calculation_mode": "explicit_rates_only",
        "unknown_pricing_display": "show_unpriced",
    },
    "privacy": {
        "retention_days": 0,  # 0 = keep forever
    },
    "notifications": {
        "budget_thresholds": [50, 75, 90, 100],
        "unusual_usage_alerts": True,
        "provider_error_notifications": True,
        "missing_pricing_alerts": True,
    },
    "dashboard": {
        "default_date_range": "7 days",
        "visible_widgets": ["tokens", "costs", "providers", "models", "budgets", "notifications"],
        "chart_presentation": "area",
    },
}


def _deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    result = dict(base)
    for k, v in override.items():
        if isinstance(v, dict) and isinstance(result.get(k), dict):
            result[k] = _deep_merge(result[k], v)
        else:
            result[k] = v
    return result


def get_preferences(db: DbSession) -> dict[str, Any]:
    row = db.scalar(select(UserSettings).where(UserSettings.profile_key == "default"))
    if row is None:
        return _deep_merge(DEFAULT_PREFERENCES, {})
    return _deep_merge(DEFAULT_PREFERENCES, row.preferences or {})


def update_preferences(db: DbSession, updates: dict[str, Any]) -> dict[str, Any]:
    row = db.scalar(select(UserSettings).where(UserSettings.profile_key == "default"))
    current = get_preferences(db)
    merged = _deep_merge(current, updates)
    if row is None:
        row = UserSettings(profile_key="default", preferences=merged)
        db.add(row)
    else:
        row.preferences = merged
    db.commit()
    db.refresh(row)
    return merged


def clear_usage_data(db: DbSession, *, confirm: bool, older_than_days: int | None = None) -> dict[str, int]:
    if not confirm:
        raise ValueError("Explicit confirmation (confirm=true) is required to clear usage data.")
    if older_than_days is not None and older_than_days > 0:
        cutoff = datetime.now(timezone.utc) - timedelta(days=older_than_days)
        res_ev = db.execute(delete(UsageEvent).where(UsageEvent.started_at < cutoff))
        res_act = db.execute(delete(ActivityEvent).where(ActivityEvent.occurred_at < cutoff))
    else:
        res_ev = db.execute(delete(UsageEvent))
        res_act = db.execute(delete(ActivityEvent))
    db.commit()
    return {
        "usage_events_deleted": int(res_ev.rowcount or 0),
        "activity_events_deleted": int(res_act.rowcount or 0),
    }
