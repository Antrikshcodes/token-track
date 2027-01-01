"""Advanced analytics engine with preset date ranges, growth comparisons, and cost separation."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession, joinedload

from tokentrack import analytics as core_analytics
from tokentrack.models import UsageEvent
from tokentrack.productivity.agents import list_agents_with_stats
from tokentrack.productivity.projects import list_projects_with_stats
from tokentrack.productivity.sessions import list_sessions_with_stats
from tokentrack.services import RateLookup, estimate_event_cost


def resolve_preset_range(
    preset: str | None,
    *,
    start_at: datetime | None = None,
    end_at: datetime | None = None,
    now: datetime | None = None,
) -> tuple[datetime | None, datetime | None]:
    """Resolve preset date filters (today, yesterday, 7d, 30d, 90d, this_month, prev_month, custom)."""
    if not preset or preset == "all":
        return start_at, end_at
    if preset == "custom":
        return start_at, end_at

    ref = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    day_start = ref.replace(hour=0, minute=0, second=0, microsecond=0)
    day_end = ref.replace(hour=23, minute=59, second=59, microsecond=999999)

    if preset == "today":
        return day_start, day_end
    if preset == "yesterday":
        y_start = day_start - timedelta(days=1)
        return y_start, y_start.replace(hour=23, minute=59, second=59, microsecond=999999)
    if preset == "7d":
        return day_start - timedelta(days=6), day_end
    if preset == "30d":
        return day_start - timedelta(days=29), day_end
    if preset == "90d":
        return day_start - timedelta(days=89), day_end
    if preset == "this_month":
        m_start = day_start.replace(day=1)
        return m_start, day_end
    if preset == "prev_month":
        this_m_start = day_start.replace(day=1)
        prev_end = this_m_start - timedelta(microseconds=1)
        prev_start = prev_end.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
        return prev_start, prev_end
    return start_at, end_at


def _previous_period(start_at: datetime | None, end_at: datetime | None) -> tuple[datetime | None, datetime | None]:
    if start_at is None or end_at is None:
        return None, None
    span = end_at - start_at
    prev_end = start_at - timedelta(microseconds=1)
    prev_start = prev_end - span
    return prev_start, prev_end


def _decimal_str(val: Decimal) -> str:
    return format(val.normalize(), "f")


def _growth_pct(current: float, previous: float) -> float | None:
    if previous == 0:
        return None if current == 0 else 100.0
    return round(((current - previous) / previous) * 100.0, 2)


def _cost_breakdown_for_events(db: DbSession, events: list[UsageEvent]) -> dict[str, Any]:
    verified_cost: dict[str, Decimal] = defaultdict(Decimal)
    estimated_cost: dict[str, Decimal] = defaultdict(Decimal)
    priced_events = 0
    unpriced_events = 0
    by_model: dict[tuple[int, str, str], dict[str, Any]] = {}
    daily_costs: dict[tuple[str, str], Decimal] = defaultdict(Decimal)

    rates = RateLookup(db)
    for ev in events:
        est = estimate_event_cost(ev, rates.match(ev))
        if est["status"] == "estimated" and est["currency"] and est["amount"] is not None:
            priced_events += 1
            cur = est["currency"]
            amt: Decimal = est["amount"]
            if ev.accuracy_status == "verified":
                verified_cost[cur] += amt
            else:
                estimated_cost[cur] += amt

            day_key = ev.started_at.astimezone(timezone.utc).date().isoformat()
            daily_costs[(day_key, cur)] += amt

            m_key = (ev.model_id, ev.model.model_name, ev.provider.name)
            entry = by_model.setdefault(
                m_key,
                {
                    "model_id": ev.model_id,
                    "model": ev.model.model_name,
                    "provider": ev.provider.name,
                    "currency": cur,
                    "total_cost": Decimal(0),
                    "request_count": 0,
                    "total_tokens": 0,
                },
            )
            entry["total_cost"] += amt
            entry["request_count"] += 1
            entry["total_tokens"] += ev.total_tokens or ((ev.input_tokens or 0) + (ev.output_tokens or 0))
        else:
            unpriced_events += 1

    model_cost_list = sorted(
        [
            {
                "model_id": v["model_id"],
                "model": v["model"],
                "provider": v["provider"],
                "currency": v["currency"],
                "total_cost": _decimal_str(v["total_cost"]),
                "average_cost_per_request": _decimal_str(v["total_cost"] / v["request_count"]),
                "request_count": v["request_count"],
                "total_tokens": v["total_tokens"],
            }
            for v in by_model.values()
        ],
        key=lambda x: Decimal(x["total_cost"]),
        reverse=True,
    )

    daily_series = [
        {"period": d, "currency": c, "amount": _decimal_str(amt)}
        for (d, c), amt in sorted(daily_costs.items())
    ]

    return {
        "verified_costs": [{"currency": c, "amount": _decimal_str(a)} for c, a in sorted(verified_cost.items())],
        "estimated_costs": [{"currency": c, "amount": _decimal_str(a)} for c, a in sorted(estimated_cost.items())],
        "priced_events": priced_events,
        "unpriced_events": unpriced_events,
        "highest_cost_models": model_cost_list[:10],
        "daily_costs": daily_series,
    }


def advanced_analytics(
    db: DbSession,
    *,
    preset: str | None = None,
    start_at: datetime | None = None,
    end_at: datetime | None = None,
) -> dict[str, Any]:
    resolved_start, resolved_end = resolve_preset_range(preset, start_at=start_at, end_at=end_at)
    ov = core_analytics.overview(db, resolved_start, resolved_end)

    ev_query = select(UsageEvent).options(joinedload(UsageEvent.model), joinedload(UsageEvent.provider))
    if resolved_start is not None:
        ev_query = ev_query.where(UsageEvent.started_at >= resolved_start.astimezone(timezone.utc))
    if resolved_end is not None:
        ev_query = ev_query.where(UsageEvent.started_at <= resolved_end.astimezone(timezone.utc))
    events = db.scalars(ev_query).all()

    cost_info = _cost_breakdown_for_events(db, events)

    # Hourly distribution
    hourly = {h: {"hour": h, "requests": 0, "tokens": 0} for h in range(24)}
    for ev in events:
        ts = ev.started_at if ev.started_at.tzinfo else ev.started_at.replace(tzinfo=timezone.utc)
        h = ts.astimezone(timezone.utc).hour
        hourly[h]["requests"] += 1
        tok = ev.total_tokens if ev.total_tokens is not None else (
            (ev.input_tokens or 0) + (ev.output_tokens or 0)
            if ev.input_tokens is not None and ev.output_tokens is not None
            else 0
        )
        hourly[h]["tokens"] += tok

    # Average tokens & cost per request
    known_req = ov["known_token_events"]
    avg_tokens_per_request = round(ov["total_tokens"] / known_req, 2) if known_req else 0.0

    # Growth comparison vs previous period
    prev_start, prev_end = _previous_period(resolved_start, resolved_end)
    growth = {"token_growth_pct": None, "request_growth_pct": None, "cost_growth_pct": None}
    if prev_start is not None and prev_end is not None:
        prev_ov = core_analytics.overview(db, prev_start, prev_end)
        growth["token_growth_pct"] = _growth_pct(ov["total_tokens"], prev_ov["total_tokens"])
        growth["request_growth_pct"] = _growth_pct(ov["event_count"], prev_ov["event_count"])

        prev_ev_q = select(UsageEvent).options(joinedload(UsageEvent.model), joinedload(UsageEvent.provider)).where(
            UsageEvent.started_at >= prev_start.astimezone(timezone.utc),
            UsageEvent.started_at <= prev_end.astimezone(timezone.utc),
        )
        prev_events = db.scalars(prev_ev_q).all()
        prev_cost_info = _cost_breakdown_for_events(db, prev_events)
        cur_usd = sum(Decimal(c["amount"]) for c in cost_info["verified_costs"] + cost_info["estimated_costs"] if c["currency"] == "USD")
        prev_usd = sum(Decimal(c["amount"]) for c in prev_cost_info["verified_costs"] + prev_cost_info["estimated_costs"] if c["currency"] == "USD")
        if cur_usd > 0 or prev_usd > 0:
            growth["cost_growth_pct"] = _growth_pct(float(cur_usd), float(prev_usd))

    models_list = core_analytics.models(db, resolved_start, resolved_end)
    most_frequent_models = sorted(models_list, key=lambda m: m["event_count"], reverse=True)[:10]

    return {
        "range": {
            "preset": preset or "all",
            "start_at": resolved_start.isoformat() if resolved_start else None,
            "end_at": resolved_end.isoformat() if resolved_end else None,
        },
        "summary": {
            **ov,
            "average_tokens_per_request": avg_tokens_per_request,
            "verified_costs": cost_info["verified_costs"],
            "estimated_costs": cost_info["estimated_costs"],
            "priced_events": cost_info["priced_events"],
            "unpriced_events": cost_info["unpriced_events"],
            "pricing_coverage_pct": round((cost_info["priced_events"] / ov["event_count"]) * 100.0, 1) if ov["event_count"] else None,
        },
        "growth": growth,
        "providers": core_analytics.providers(db, resolved_start, resolved_end),
        "models": models_list,
        "most_frequent_models": most_frequent_models,
        "highest_cost_models": cost_info["highest_cost_models"],
        "agents": list_agents_with_stats(db, start_at=resolved_start, end_at=resolved_end),
        "projects": list_projects_with_stats(db, start_at=resolved_start, end_at=resolved_end),
        "sessions": list_sessions_with_stats(db, limit=25)["items"],
        "trends": {
            "daily": core_analytics.time_buckets(db, "daily", resolved_start, resolved_end),
            "weekly": core_analytics.time_buckets(db, "weekly", resolved_start, resolved_end),
            "monthly": core_analytics.time_buckets(db, "monthly", resolved_start, resolved_end),
            "hourly": list(hourly.values()),
            "daily_costs": cost_info["daily_costs"],
        },
    }
