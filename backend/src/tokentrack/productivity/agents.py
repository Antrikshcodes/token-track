"""Agent registry and analytics service."""
from __future__ import annotations

import re
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession, joinedload

from tokentrack.models import Agent, Provider, UsageEvent
from tokentrack.services import estimate_event_cost, rate_for_event


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-")
    return slug or "agent"


def _aware(value: datetime | None) -> datetime | None:
    if value is not None and (value.tzinfo is None or value.utcoffset() is None):
        return value.replace(tzinfo=timezone.utc)
    return value


def create_agent(
    db: DbSession,
    *,
    name: str,
    agent_type: str = "custom",
    agent_identifier: str | None = None,
    provider_name: str | None = None,
    description: str | None = None,
) -> Agent:
    clean_name = name.strip()
    clean_type = agent_type.strip() or "custom"
    identifier = (agent_identifier or _slugify(f"{clean_name}-{clean_type}")).strip()

    provider_id: int | None = None
    if provider_name:
        provider = db.scalar(select(Provider).where(Provider.name == provider_name.strip()))
        if provider is None:
            provider = Provider(name=provider_name.strip(), provider_type="unknown")
            db.add(provider)
            db.flush()
        provider_id = provider.id

    existing = db.scalar(select(Agent).where(Agent.name == clean_name, Agent.agent_type == clean_type))
    if existing is not None:
        raise ValueError(f"Agent '{clean_name}' of type '{clean_type}' already exists.")
    if db.scalar(select(Agent).where(Agent.agent_identifier == identifier)) is not None:
        identifier = f"{identifier}-{int(datetime.now(timezone.utc).timestamp())}"

    now = datetime.now(timezone.utc)
    agent = Agent(
        name=clean_name,
        agent_identifier=identifier,
        agent_type=clean_type,
        provider_id=provider_id,
        description=description.strip() if description else None,
        status="available",
        first_seen_at=now,
        last_active_at=now,
    )
    db.add(agent)
    db.commit()
    db.refresh(agent)
    return agent


def update_agent(
    db: DbSession,
    agent: Agent,
    *,
    name: str | None = None,
    agent_type: str | None = None,
    provider_name: str | None = None,
    description: str | None = None,
    status: str | None = None,
) -> Agent:
    if name is not None and name.strip():
        agent.name = name.strip()
    if agent_type is not None and agent_type.strip():
        agent.agent_type = agent_type.strip()
    if description is not None:
        agent.description = description.strip() or None
    if status is not None and status.strip():
        agent.status = status.strip()
    if provider_name is not None:
        if provider_name.strip():
            provider = db.scalar(select(Provider).where(Provider.name == provider_name.strip()))
            if provider is None:
                provider = Provider(name=provider_name.strip(), provider_type="unknown")
                db.add(provider)
                db.flush()
            agent.provider_id = provider.id
        else:
            agent.provider_id = None
    db.commit()
    db.refresh(agent)
    return agent


def agent_summary(
    db: DbSession,
    agent: Agent,
    *,
    start_at: datetime | None = None,
    end_at: datetime | None = None,
) -> dict[str, Any]:
    query = (
        select(UsageEvent)
        .options(joinedload(UsageEvent.model), joinedload(UsageEvent.project), joinedload(UsageEvent.provider))
        .where(UsageEvent.agent_id == agent.id)
    )
    if start_at is not None:
        query = query.where(UsageEvent.started_at >= start_at.astimezone(timezone.utc))
    if end_at is not None:
        query = query.where(UsageEvent.started_at <= end_at.astimezone(timezone.utc))
    events = db.scalars(query).all()

    input_tokens = sum(e.input_tokens or 0 for e in events)
    output_tokens = sum(e.output_tokens or 0 for e in events)
    total_tokens = sum(
        e.total_tokens if e.total_tokens is not None else ((e.input_tokens or 0) + (e.output_tokens or 0) if e.input_tokens is not None and e.output_tokens is not None else 0)
        for e in events
    )
    models = sorted({e.model.model_name for e in events if e.model})
    projects = sorted({e.project.name for e in events if e.project})

    costs_by_currency: dict[str, Decimal] = {}
    unpriced_events = 0
    for event in events:
        est = estimate_event_cost(event, rate_for_event(db, event))
        if est["status"] == "estimated" and est["currency"]:
            costs_by_currency[est["currency"]] = costs_by_currency.get(est["currency"], Decimal(0)) + est["amount"]
        else:
            unpriced_events += 1

    last_event_ts = max((e.started_at for e in events), default=None)
    first_event_ts = min((e.started_at for e in events), default=None)

    return {
        "id": agent.id,
        "name": agent.name,
        "agent_identifier": agent.agent_identifier or _slugify(agent.name),
        "agent_type": agent.agent_type,
        "provider": agent.provider.name if agent.provider else None,
        "description": agent.description,
        "status": agent.status,
        "associated_models": models,
        "associated_projects": projects,
        "first_seen_at": _aware(agent.first_seen_at or first_event_ts or agent.created_at),
        "last_active_at": _aware(last_event_ts or agent.last_active_at or agent.created_at),
        "total_requests": len(events),
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": total_tokens,
        "estimated_costs": [
            {"currency": cur, "amount": format(amt.normalize(), "f")} for cur, amt in sorted(costs_by_currency.items())
        ],
        "unpriced_events": unpriced_events,
    }


def list_agents_with_stats(
    db: DbSession,
    *,
    start_at: datetime | None = None,
    end_at: datetime | None = None,
) -> list[dict[str, Any]]:
    agents = db.scalars(select(Agent).options(joinedload(Agent.provider)).order_by(Agent.name.asc())).all()
    return [agent_summary(db, agent, start_at=start_at, end_at=end_at) for agent in agents]
