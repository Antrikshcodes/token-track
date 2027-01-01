"""Configurable alert generation and notification centre service."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

from tokentrack.models import Budget, IntegrationState, Notification, Provider, UsageEvent
from tokentrack.phase7.budgets import evaluate_budget
from tokentrack.phase7.settings_service import get_preferences
from tokentrack.services import rate_for_event


def _aware(dt: datetime | None) -> datetime | None:
    if dt is not None and (dt.tzinfo is None or dt.utcoffset() is None):
        return dt.replace(tzinfo=timezone.utc)
    return dt


def _create_notification_if_new(
    db: DbSession,
    *,
    dedupe_key: str,
    alert_type: str,
    severity: str,
    title: str,
    message: str,
    budget_id: int | None = None,
    provider_id: int | None = None,
    project_id: int | None = None,
    metadata: dict[str, Any] | None = None,
) -> Notification | None:
    existing = db.scalar(select(Notification).where(Notification.dedupe_key == dedupe_key))
    if existing is not None:
        return None
    notif = Notification(
        alert_type=alert_type,
        severity=severity,
        title=title[:200],
        message=message[:1000],
        dedupe_key=dedupe_key[:128],
        budget_id=budget_id,
        provider_id=provider_id,
        project_id=project_id,
        event_metadata=metadata or {},
    )
    db.add(notif)
    db.flush()
    return notif


def evaluate_alerts(db: DbSession, *, now: datetime | None = None) -> list[dict[str, Any]]:
    """Evaluate budgets, provider errors, missing pricing, and unusual usage spikes with deduplication."""
    ref = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    prefs = get_preferences(db)
    notif_prefs = prefs.get("notifications", {})
    thresholds = sorted(set(int(t) for t in notif_prefs.get("budget_thresholds", [50, 75, 90, 100])))
    created: list[Notification] = []

    # 1. Budget threshold alerts
    budgets = db.scalars(select(Budget).where(Budget.enabled.is_(True))).all()
    for budget in budgets:
        status = evaluate_budget(db, budget, now=ref)
        pct = status["percentage_consumed"]
        win_key = status["window_start"].strftime("%Y%m%d")
        for threshold in thresholds:
            if pct >= threshold:
                sev = "critical" if threshold >= 100 else ("warning" if threshold >= 75 else "info")
                n = _create_notification_if_new(
                    db,
                    dedupe_key=f"budget:{budget.id}:{win_key}:{threshold}",
                    alert_type=f"budget_{threshold}",
                    severity=sev,
                    title=f"Budget '{budget.name}' reached {threshold}%",
                    message=(
                        f"Spent {status['current_spending']} {budget.currency} of "
                        f"{status['amount']} {budget.currency} ({pct:.1f}%)."
                    ),
                    budget_id=budget.id,
                    provider_id=budget.provider_id,
                    project_id=budget.project_id,
                    metadata={"threshold": threshold, "percentage_consumed": pct},
                )
                if n is not None:
                    created.append(n)

    # 2. Provider connection / integration errors
    if notif_prefs.get("provider_error_notifications", True):
        states = db.scalars(select(IntegrationState).where(IntegrationState.status == "error")).all()
        for st in states:
            err_text = st.last_error or "Unknown provider error"
            prov = db.scalar(select(Provider).where(Provider.name == st.provider_name))
            day_key = ref.strftime("%Y%m%d")
            n = _create_notification_if_new(
                db,
                dedupe_key=f"provider_err:{st.provider_name}:{day_key}:{hash(err_text) & 0xFFFF}",
                alert_type="provider_connection_failure",
                severity="warning",
                title=f"{st.provider_name} connection error",
                message=err_text,
                provider_id=prov.id if prov else None,
                metadata={"endpoint": st.endpoint},
            )
            if n is not None:
                created.append(n)

    # 3. Missing pricing information
    if notif_prefs.get("missing_pricing_alerts", True):
        recent_events = db.scalars(select(UsageEvent).order_by(UsageEvent.started_at.desc()).limit(200)).all()
        unpriced_providers: set[tuple[int, str]] = set()
        for ev in recent_events:
            if ev.input_tokens is not None and ev.output_tokens is not None and rate_for_event(db, ev) is None:
                prov = db.get(Provider, ev.provider_id)
                if prov:
                    unpriced_providers.add((prov.id, prov.name))
        for pid, pname in sorted(unpriced_providers):
            n = _create_notification_if_new(
                db,
                dedupe_key=f"missing_pricing:{pid}:{ref.strftime('%Y%m')}",
                alert_type="missing_pricing",
                severity="info",
                title=f"Missing pricing rate for {pname}",
                message=f"Usage events exist for {pname} without a configured CostRate. Costs are shown as unpriced.",
                provider_id=pid,
            )
            if n is not None:
                created.append(n)

    # 4. Unusual token usage spike (today > 2x 7-day daily average, minimum 1000 tokens)
    if notif_prefs.get("unusual_usage_alerts", True):
        today_start = ref.replace(hour=0, minute=0, second=0, microsecond=0)
        week_start = today_start - timedelta(days=7)
        today_tokens = int(
            db.scalar(
                select(func.coalesce(func.sum(UsageEvent.total_tokens), 0)).where(UsageEvent.started_at >= today_start)
            )
            or 0
        )
        prior_tokens = int(
            db.scalar(
                select(func.coalesce(func.sum(UsageEvent.total_tokens), 0)).where(
                    UsageEvent.started_at >= week_start,
                    UsageEvent.started_at < today_start,
                )
            )
            or 0
        )
        daily_avg = prior_tokens / 7.0
        if today_tokens >= 1000 and daily_avg > 0 and today_tokens > daily_avg * 2.0:
            n = _create_notification_if_new(
                db,
                dedupe_key=f"usage_spike:{ref.strftime('%Y%m%d')}",
                alert_type="unusual_token_usage",
                severity="warning",
                title="Unusual token usage detected",
                message=f"Today's usage ({today_tokens:,} tokens) is more than 2x the 7-day daily average ({int(daily_avg):,}).",
                metadata={"today_tokens": today_tokens, "daily_avg": round(daily_avg, 1)},
            )
            if n is not None:
                created.append(n)

    db.commit()
    return [_notif_dict(n) for n in created]


def _notif_dict(n: Notification) -> dict[str, Any]:
    return {
        "id": n.id,
        "alert_type": n.alert_type,
        "severity": n.severity,
        "title": n.title,
        "message": n.message,
        "is_read": n.is_read,
        "is_dismissed": n.is_dismissed,
        "budget_id": n.budget_id,
        "provider_id": n.provider_id,
        "project_id": n.project_id,
        "metadata": n.event_metadata or {},
        "created_at": _aware(n.created_at),
    }


def list_notifications(
    db: DbSession,
    *,
    include_dismissed: bool = False,
    unread_only: bool = False,
    limit: int = 50,
) -> dict[str, Any]:
    filters = []
    if not include_dismissed:
        filters.append(Notification.is_dismissed.is_(False))
    if unread_only:
        filters.append(Notification.is_read.is_(False))

    items = db.scalars(
        select(Notification).where(*filters).order_by(Notification.created_at.desc(), Notification.id.desc()).limit(limit)
    ).all()
    unread_count = int(
        db.scalar(
            select(func.count(Notification.id)).where(
                Notification.is_dismissed.is_(False),
                Notification.is_read.is_(False),
            )
        )
        or 0
    )
    return {"items": [_notif_dict(n) for n in items], "unread_count": unread_count}


def mark_notification(db: DbSession, notification_id: int, *, is_read: bool | None = None, is_dismissed: bool | None = None) -> dict[str, Any] | None:
    notif = db.get(Notification, notification_id)
    if notif is None:
        return None
    if is_read is not None:
        notif.is_read = is_read
    if is_dismissed is not None:
        notif.is_dismissed = is_dismissed
    db.commit()
    db.refresh(notif)
    return _notif_dict(notif)
