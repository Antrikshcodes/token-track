from datetime import datetime, timezone

from decimal import Decimal

from sqlalchemy import and_, case, distinct, func, select
from sqlalchemy.orm import Session

from tokentrack.models import CostRate, Model, Project, Provider, UsageEvent


def _filtered_events(start_at: datetime | None, end_at: datetime | None):
    query = select(UsageEvent)
    if start_at is not None:
        query = query.where(UsageEvent.started_at >= start_at.astimezone(timezone.utc))
    if end_at is not None:
        query = query.where(UsageEvent.started_at <= end_at.astimezone(timezone.utc))
    return query


def _where_dates(query, start_at: datetime | None, end_at: datetime | None):
    if start_at is not None:
        query = query.where(UsageEvent.started_at >= start_at.astimezone(timezone.utc))
    if end_at is not None:
        query = query.where(UsageEvent.started_at <= end_at.astimezone(timezone.utc))
    return query


def _known_total_expression():
    input_output_known = and_(UsageEvent.input_tokens.is_not(None), UsageEvent.output_tokens.is_not(None))
    return func.coalesce(UsageEvent.total_tokens, case((input_output_known, UsageEvent.input_tokens + UsageEvent.output_tokens), else_=None))


def overview(db: Session, start_at: datetime | None = None, end_at: datetime | None = None) -> dict:
    total_expr = _known_total_expression()
    query = select(
        func.coalesce(func.sum(total_expr), 0),
        func.coalesce(func.sum(UsageEvent.input_tokens), 0),
        func.coalesce(func.sum(UsageEvent.output_tokens), 0),
        func.count(UsageEvent.id),
        func.count(distinct(UsageEvent.session_id)),
        func.coalesce(func.sum(UsageEvent.inference_duration_ms), 0),
        func.count(total_expr),
        func.coalesce(func.sum(case((total_expr.is_(None), 1), else_=0)), 0),
    )
    row = db.execute(_where_dates(query, start_at, end_at)).one()
    return {"total_tokens": int(row[0] or 0), "input_tokens": int(row[1]), "output_tokens": int(row[2]), "event_count": int(row[3]), "session_count": int(row[4]), "inference_duration_ms": int(row[5]), "known_token_events": int(row[6]), "unknown_token_events": int(row[7])}


def providers(db: Session, start_at: datetime | None = None, end_at: datetime | None = None) -> list[dict]:
    total_expr = _known_total_expression()
    query = select(Provider.id, Provider.name, func.coalesce(func.sum(total_expr), 0), func.count(UsageEvent.id), func.sum(case((total_expr.is_(None), 1), else_=0))).join(UsageEvent, UsageEvent.provider_id == Provider.id)
    query = _where_dates(query, start_at, end_at).group_by(Provider.id, Provider.name).order_by(func.sum(total_expr).desc())
    rows = db.execute(query).all()
    total = sum(int(row[2] or 0) for row in rows)
    return [{"provider_id": row[0], "provider": row[1], "total_tokens": int(row[2] or 0), "event_count": int(row[3]), "unknown_token_events": int(row[4] or 0), "share": int(row[2] or 0) / total if total else 0.0} for row in rows]


def models(db: Session, start_at: datetime | None = None, end_at: datetime | None = None) -> list[dict]:
    total_expr = _known_total_expression()
    query = select(Model.id, Model.model_name, Provider.name, func.coalesce(func.sum(total_expr), 0), func.count(UsageEvent.id), func.avg(total_expr), func.sum(case((total_expr.is_(None), 1), else_=0))).join(UsageEvent, UsageEvent.model_id == Model.id).join(Provider, Provider.id == Model.provider_id)
    query = _where_dates(query, start_at, end_at).group_by(Model.id, Model.model_name, Provider.name).order_by(func.sum(total_expr).desc())
    return [{"model_id": row[0], "model": row[1], "provider": row[2], "total_tokens": int(row[3] or 0), "event_count": int(row[4]), "average_tokens_per_request": float(row[5] or 0), "unknown_token_events": int(row[6] or 0)} for row in db.execute(query).all()]


def time_buckets(db: Session, period: str, start_at: datetime | None = None, end_at: datetime | None = None) -> list[dict]:
    if period == "daily":
        bucket = func.date(UsageEvent.started_at)
    elif period == "weekly":
        bucket = func.strftime("%Y-W%W", UsageEvent.started_at)
    else:
        bucket = func.strftime("%Y-%m", UsageEvent.started_at)
    total_expr = _known_total_expression()
    query = select(bucket.label("period"), func.coalesce(func.sum(total_expr), 0).label("tokens"), func.count(UsageEvent.id).label("events"), func.sum(case((total_expr.is_(None), 1), else_=0)).label("unknown"))
    query = _where_dates(query, start_at, end_at).group_by(bucket).order_by(bucket)
    return [{"period": row.period, "total_tokens": int(row.tokens or 0), "event_count": int(row.events), "unknown_token_events": int(row.unknown or 0)} for row in db.execute(query).all()]


def projects(db: Session, start_at: datetime | None = None, end_at: datetime | None = None) -> list[dict]:
    total_expr = _known_total_expression()
    events_on = [UsageEvent.project_id == Project.id]
    if start_at is not None:
        events_on.append(UsageEvent.started_at >= start_at.astimezone(timezone.utc))
    if end_at is not None:
        events_on.append(UsageEvent.started_at <= end_at.astimezone(timezone.utc))
    query = select(Project.id, Project.name, func.coalesce(func.sum(total_expr), 0), func.count(distinct(UsageEvent.session_id)), func.sum(case((total_expr.is_(None), 1), else_=0))).outerjoin(UsageEvent, and_(*events_on)).group_by(Project.id, Project.name).order_by(func.sum(total_expr).desc())
    return [{"project_id": row[0], "project": row[1], "total_tokens": int(row[2] or 0), "session_count": int(row[3]), "unknown_token_events": int(row[4] or 0)} for row in db.execute(query).all()]


def costs(db: Session, start_at: datetime | None = None, end_at: datetime | None = None) -> dict:
    def decimal_text(value: Decimal) -> str:
        return format(value.normalize(), "f")

    event_time = func.coalesce(UsageEvent.completed_at, UsageEvent.started_at)
    rank = func.row_number().over(
        partition_by=UsageEvent.id,
        order_by=(case((CostRate.model_id == UsageEvent.model_id, 0), else_=1), CostRate.effective_from.desc(), CostRate.id.desc()),
    ).label("rate_rank")
    candidates = select(
        UsageEvent.id.label("event_id"), CostRate.id.label("rate_id"), CostRate.currency.label("currency"),
        CostRate.input_price_per_million.label("input_rate"), CostRate.output_price_per_million.label("output_rate"),
        CostRate.cached_input_price_per_million.label("cached_rate"), rank,
    ).select_from(UsageEvent).outerjoin(
        CostRate,
        and_(CostRate.provider_id == UsageEvent.provider_id, (CostRate.model_id == UsageEvent.model_id) | CostRate.model_id.is_(None), CostRate.effective_from <= event_time, (CostRate.effective_until.is_(None)) | (CostRate.effective_until >= event_time)),
    )
    candidates = _where_dates(candidates, start_at, end_at).subquery()
    input_count = func.coalesce(UsageEvent.input_tokens, 0)
    cached_count = func.coalesce(UsageEvent.cached_tokens, 0)
    cached_used = case((cached_count > input_count, input_count), else_=cached_count)
    priced = and_(candidates.c.rate_id.is_not(None), UsageEvent.input_tokens.is_not(None), UsageEvent.output_tokens.is_not(None))
    amount = ((input_count - cached_used) * candidates.c.input_rate + cached_used * func.coalesce(candidates.c.cached_rate, candidates.c.input_rate) + func.coalesce(UsageEvent.output_tokens, 0) * candidates.c.output_rate) / 1_000_000
    query = select(
        Provider.id, Provider.name, Model.id, Model.model_name, candidates.c.currency,
        func.coalesce(func.sum(case((priced, amount), else_=0)), 0),
        func.sum(case((priced, 1), else_=0)), func.count(UsageEvent.id),
    ).join(candidates, and_(candidates.c.event_id == UsageEvent.id, candidates.c.rate_rank == 1)).join(Provider, Provider.id == UsageEvent.provider_id).join(Model, Model.id == UsageEvent.model_id).group_by(Provider.id, Provider.name, Model.id, Model.model_name, candidates.c.currency)
    rows = db.execute(query).all()
    model_rows = []
    provider_totals: dict[tuple[str, str | None], dict] = {}
    grand_totals: dict[str, Decimal] = {}
    unpriced_events = 0
    for row in rows:
        provider_id, provider_name, model_id, model_name, currency, raw_amount, priced_count, event_count = row
        priced_count, event_count = int(priced_count or 0), int(event_count or 0)
        unpriced = event_count - priced_count
        amount_decimal = Decimal(str(raw_amount or 0))
        model_rows.append({"model_id": model_id, "model": model_name, "provider": provider_name, "currency": currency, "estimated_cost": decimal_text(amount_decimal) if currency else None, "priced_events": priced_count, "unpriced_events": unpriced})
        key = (provider_name, currency)
        aggregate = provider_totals.setdefault(key, {"provider_id": provider_id, "provider": provider_name, "currency": currency, "estimated_cost": Decimal(0), "priced_events": 0, "unpriced_events": 0})
        aggregate["estimated_cost"] += amount_decimal
        aggregate["priced_events"] += priced_count
        aggregate["unpriced_events"] += unpriced
        unpriced_events += unpriced
        if currency:
            grand_totals[currency] = grand_totals.get(currency, Decimal(0)) + amount_decimal
    providers_result = [{**row, "estimated_cost": decimal_text(row["estimated_cost"])} for row in provider_totals.values()]
    return {"estimated_totals": [{"currency": currency, "amount": decimal_text(amount)} for currency, amount in sorted(grand_totals.items())], "providers": providers_result, "models": model_rows, "unpriced_events": unpriced_events}


def unified_summary(db: Session, start_at: datetime | None = None, end_at: datetime | None = None) -> dict:
    """Return cross-provider analytics comparing local and cloud AI usage."""
    total_expr = _known_total_expression()
    overview_query = select(
        func.coalesce(func.sum(total_expr), 0),
        func.coalesce(func.sum(UsageEvent.input_tokens), 0),
        func.coalesce(func.sum(UsageEvent.output_tokens), 0),
        func.coalesce(func.sum(UsageEvent.cached_tokens), 0),
        func.coalesce(func.sum(UsageEvent.reasoning_tokens), 0),
        func.count(UsageEvent.id),
        func.avg(UsageEvent.inference_duration_ms),
        func.count(distinct(UsageEvent.provider_id)),
        func.coalesce(func.sum(case((total_expr.is_(None), 1), else_=0)), 0),
    )
    ov = db.execute(_where_dates(overview_query, start_at, end_at)).one()

    provider_query = (
        select(
            Provider.id,
            Provider.name,
            Provider.provider_type,
            func.coalesce(func.sum(UsageEvent.input_tokens), 0),
            func.coalesce(func.sum(UsageEvent.output_tokens), 0),
            func.coalesce(func.sum(UsageEvent.cached_tokens), 0),
            func.coalesce(func.sum(total_expr), 0),
            func.count(UsageEvent.id),
            func.avg(UsageEvent.inference_duration_ms),
            func.coalesce(func.sum(case((total_expr.is_(None), 1), else_=0)), 0),
        )
        .join(UsageEvent, UsageEvent.provider_id == Provider.id)
    )
    provider_rows = db.execute(
        _where_dates(provider_query, start_at, end_at)
        .group_by(Provider.id, Provider.name, Provider.provider_type)
        .order_by(func.coalesce(func.sum(total_expr), 0).desc())
    ).all()

    grand_tokens = sum(int(r[6] or 0) for r in provider_rows)
    cost_data = costs(db, start_at, end_at)
    cost_by_provider: dict[int, list[dict]] = {}
    for pcost in cost_data["providers"]:
        if pcost["currency"] is not None:
            cost_by_provider.setdefault(pcost["provider_id"], []).append(
                {"currency": pcost["currency"], "amount": pcost["estimated_cost"]}
            )

    provider_items = [
        {
            "provider_id": row[0],
            "provider": row[1],
            "provider_type": row[2],
            "input_tokens": int(row[3] or 0),
            "output_tokens": int(row[4] or 0),
            "cached_tokens": int(row[5] or 0),
            "total_tokens": int(row[6] or 0),
            "request_count": int(row[7] or 0),
            "average_duration_ms": float(row[8]) if row[8] is not None else None,
            "unknown_token_events": int(row[9] or 0),
            "share": (int(row[6] or 0) / grand_tokens) if grand_tokens else 0.0,
            "estimated_costs": cost_by_provider.get(row[0], []),
        }
        for row in provider_rows
    ]

    return {
        "overview": {
            "total_tokens": int(ov[0] or 0),
            "input_tokens": int(ov[1] or 0),
            "output_tokens": int(ov[2] or 0),
            "cached_tokens": int(ov[3] or 0),
            "reasoning_tokens": int(ov[4] or 0),
            "total_requests": int(ov[5] or 0),
            "average_duration_ms": float(ov[6]) if ov[6] is not None else None,
            "active_providers": int(ov[7] or 0),
            "unknown_token_events": int(ov[8] or 0),
        },
        "providers": provider_items,
        "models": models(db, start_at, end_at),
        "daily": time_buckets(db, "daily", start_at, end_at),
        "costs": cost_data,
    }
