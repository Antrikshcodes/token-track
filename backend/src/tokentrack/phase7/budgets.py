"""Budget management, period window calculation, and spending projections."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession, joinedload

from tokentrack.models import Agent, Budget, Model, Project, Provider, UsageEvent
from tokentrack.services import RateLookup, estimate_event_cost


def _aware(dt: datetime | None) -> datetime | None:
    if dt is not None and (dt.tzinfo is None or dt.utcoffset() is None):
        return dt.replace(tzinfo=timezone.utc)
    return dt


def budget_period_window(budget: Budget, now: datetime | None = None) -> tuple[datetime, datetime]:
    """Return (window_start, window_end) in UTC for a budget's configured period."""
    ref = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    day_start = ref.replace(hour=0, minute=0, second=0, microsecond=0)

    if budget.period == "daily":
        return day_start, day_start + timedelta(days=1) - timedelta(microseconds=1)
    if budget.period == "weekly":
        week_start = day_start - timedelta(days=day_start.weekday())
        return week_start, week_start + timedelta(days=7) - timedelta(microseconds=1)
    if budget.period == "monthly":
        month_start = day_start.replace(day=1)
        if month_start.month == 12:
            next_month = month_start.replace(year=month_start.year + 1, month=1)
        else:
            next_month = month_start.replace(month=month_start.month + 1)
        return month_start, next_month - timedelta(microseconds=1)

    # Custom period
    start = _aware(budget.start_date) or day_start
    end = _aware(budget.end_date) or (day_start + timedelta(days=30) - timedelta(microseconds=1))
    return start, end


def evaluate_budget(db: DbSession, budget: Budget, *, now: datetime | None = None) -> dict[str, Any]:
    ref = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    win_start, win_end = budget_period_window(budget, ref)

    filters = [
        UsageEvent.started_at >= win_start,
        UsageEvent.started_at <= win_end,
    ]
    if budget.provider_id is not None:
        filters.append(UsageEvent.provider_id == budget.provider_id)
    if budget.project_id is not None:
        filters.append(UsageEvent.project_id == budget.project_id)
    if budget.model_id is not None:
        filters.append(UsageEvent.model_id == budget.model_id)
    if budget.agent_id is not None:
        filters.append(UsageEvent.agent_id == budget.agent_id)

    events = db.scalars(select(UsageEvent).where(*filters)).all()

    spent = Decimal(0)
    priced_events = 0
    unpriced_events = 0
    currency_mismatch_events = 0

    rates = RateLookup(db)
    for ev in events:
        est = estimate_event_cost(ev, rates.match(ev))
        if est["status"] == "estimated" and est["amount"] is not None:
            if est["currency"] == budget.currency:
                spent += est["amount"]
                priced_events += 1
            else:
                currency_mismatch_events += 1
        else:
            unpriced_events += 1

    amount = Decimal(str(budget.amount))
    remaining = amount - spent
    pct_consumed = float((spent / amount) * Decimal(100)) if amount > 0 else 0.0

    # Linear projection based on observed elapsed fraction of the window
    total_window_secs = max(1.0, (win_end - win_start).total_seconds())
    elapsed_secs = max(1.0, min(total_window_secs, (ref - win_start).total_seconds()))
    projected_spend: Decimal | None = None
    if priced_events > 0 and elapsed_secs >= 60:
        projected_spend = (spent / Decimal(str(elapsed_secs))) * Decimal(str(total_window_secs))

    return {
        "id": budget.id,
        "name": budget.name,
        "amount": format(amount.normalize(), "f"),
        "currency": budget.currency,
        "period": budget.period,
        "start_date": _aware(budget.start_date),
        "end_date": _aware(budget.end_date),
        "window_start": win_start,
        "window_end": win_end,
        "provider_id": budget.provider_id,
        "provider_name": budget.provider.name if budget.provider else None,
        "project_id": budget.project_id,
        "project_name": budget.project.name if budget.project else None,
        "model_id": budget.model_id,
        "model_name": budget.model.model_name if budget.model else None,
        "agent_id": budget.agent_id,
        "agent_name": budget.agent.name if budget.agent else None,
        "enabled": budget.enabled,
        "current_spending": format(spent.normalize(), "f"),
        "remaining_budget": format(remaining.normalize(), "f"),
        "percentage_consumed": round(pct_consumed, 2),
        "projected_spending": format(projected_spend.quantize(Decimal("0.0001")).normalize(), "f") if projected_spend is not None else None,
        "is_projection_estimated": projected_spend is not None,
        "total_events": len(events),
        "priced_events": priced_events,
        "unpriced_events": unpriced_events,
        "currency_mismatch_events": currency_mismatch_events,
        "incomplete_cost_coverage": unpriced_events > 0,
    }


def list_budgets_with_status(db: DbSession, *, now: datetime | None = None) -> list[dict[str, Any]]:
    budgets = db.scalars(
        select(Budget)
        .options(
            joinedload(Budget.provider),
            joinedload(Budget.project),
            joinedload(Budget.model),
            joinedload(Budget.agent),
        )
        .order_by(Budget.created_at.desc())
    ).all()
    return [evaluate_budget(db, b, now=now) for b in budgets]


def create_budget(
    db: DbSession,
    *,
    name: str,
    amount: Decimal,
    currency: str = "USD",
    period: str = "monthly",
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    provider_id: int | None = None,
    project_id: int | None = None,
    model_id: int | None = None,
    agent_id: int | None = None,
    enabled: bool = True,
) -> Budget:
    if provider_id is not None and db.get(Provider, provider_id) is None:
        raise LookupError("provider_id does not exist")
    if project_id is not None and db.get(Project, project_id) is None:
        raise LookupError("project_id does not exist")
    if model_id is not None and db.get(Model, model_id) is None:
        raise LookupError("model_id does not exist")
    if agent_id is not None and db.get(Agent, agent_id) is None:
        raise LookupError("agent_id does not exist")

    budget = Budget(
        name=name.strip(),
        amount=amount,
        currency=currency.upper(),
        period=period,
        start_date=_aware(start_date),
        end_date=_aware(end_date),
        provider_id=provider_id,
        project_id=project_id,
        model_id=model_id,
        agent_id=agent_id,
        enabled=enabled,
    )
    db.add(budget)
    db.commit()
    db.refresh(budget)
    return budget
