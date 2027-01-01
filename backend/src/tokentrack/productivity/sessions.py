"""AI session lifecycle management and usage aggregation."""
from __future__ import annotations

import uuid
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession, joinedload

from tokentrack.models import Agent, Model, Project, Provider, Session as TrackingSession, UsageEvent
from tokentrack.productivity.activity import record_activity
from tokentrack.services import estimate_event_cost, rate_for_event


def _aware(value: datetime | None) -> datetime | None:
    if value is not None and (value.tzinfo is None or value.utcoffset() is None):
        return value.replace(tzinfo=timezone.utc)
    return value


def _seconds_between(start: datetime, end: datetime) -> int:
    s = _aware(start) or start
    e = _aware(end) or end
    return max(0, int((e - s).total_seconds()))


def start_session(
    db: DbSession,
    *,
    session_name: str | None = None,
    project_id: int | None = None,
    agent_id: int | None = None,
    provider_name: str | None = None,
    model_name: str | None = None,
    started_at: datetime | None = None,
) -> TrackingSession:
    if project_id is not None and db.get(Project, project_id) is None:
        raise LookupError("project_id does not reference a known project")
    if agent_id is not None and db.get(Agent, agent_id) is None:
        raise LookupError("agent_id does not reference a known agent")

    provider_id: int | None = None
    model_id: int | None = None
    if provider_name:
        provider = db.scalar(select(Provider).where(Provider.name == provider_name.strip()))
        if provider is None:
            provider = Provider(name=provider_name.strip(), provider_type="unknown")
            db.add(provider)
            db.flush()
        provider_id = provider.id
        if model_name:
            model = db.scalar(
                select(Model).where(Model.provider_id == provider.id, Model.model_identifier == model_name.strip())
            )
            if model is None:
                model = Model(
                    provider_id=provider.id,
                    model_name=model_name.strip(),
                    model_identifier=model_name.strip(),
                )
                db.add(model)
                db.flush()
            model_id = model.id

    ts = (started_at or datetime.now(timezone.utc)).astimezone(timezone.utc)
    session = TrackingSession(
        session_identifier=f"sess_{uuid.uuid4().hex[:12]}",
        session_name=session_name.strip() if session_name else "AI Work Session",
        provider_id=provider_id,
        model_id=model_id,
        agent_id=agent_id,
        project_id=project_id,
        status="active",
        started_at=ts,
        active_duration_seconds=0,
        last_activity_at=ts,
    )
    db.add(session)
    db.flush()

    record_activity(
        db,
        event_type="session_started",
        description=f"Started session '{session.session_name}'",
        occurred_at=ts,
        session_id=session.id,
        agent_id=agent_id,
        project_id=project_id,
        provider_id=provider_id,
        commit=False,
    )
    db.commit()
    db.refresh(session)
    return session


def pause_session(db: DbSession, session: TrackingSession, *, at: datetime | None = None) -> TrackingSession:
    if session.status == "completed":
        raise ValueError("Cannot pause a completed session.")
    if session.status == "paused":
        return session
    now = (at or datetime.now(timezone.utc)).astimezone(timezone.utc)
    segment_start = _aware(session.last_activity_at) or _aware(session.started_at) or now
    session.active_duration_seconds = max(0, (session.active_duration_seconds or 0) + _seconds_between(segment_start, now))
    session.paused_at = now
    session.last_activity_at = now
    session.status = "paused"

    record_activity(
        db,
        event_type="session_paused",
        description=f"Paused session '{session.session_name}'",
        occurred_at=now,
        session_id=session.id,
        agent_id=session.agent_id,
        project_id=session.project_id,
        provider_id=session.provider_id,
        commit=False,
    )
    db.commit()
    db.refresh(session)
    return session


def resume_session(db: DbSession, session: TrackingSession, *, at: datetime | None = None) -> TrackingSession:
    if session.status == "completed":
        raise ValueError("Cannot resume a completed session.")
    if session.status == "active":
        return session
    now = (at or datetime.now(timezone.utc)).astimezone(timezone.utc)
    session.paused_at = None
    session.last_activity_at = now
    session.status = "active"

    record_activity(
        db,
        event_type="session_resumed",
        description=f"Resumed session '{session.session_name}'",
        occurred_at=now,
        session_id=session.id,
        agent_id=session.agent_id,
        project_id=session.project_id,
        provider_id=session.provider_id,
        commit=False,
    )
    db.commit()
    db.refresh(session)
    return session


def end_session(db: DbSession, session: TrackingSession, *, at: datetime | None = None) -> TrackingSession:
    if session.status == "completed":
        return session
    now = (at or datetime.now(timezone.utc)).astimezone(timezone.utc)
    started = _aware(session.started_at) or now
    if now < started:
        now = started

    if session.status == "active":
        segment_start = _aware(session.last_activity_at) or started
        session.active_duration_seconds = max(
            0, (session.active_duration_seconds or 0) + _seconds_between(segment_start, now)
        )
    session.ended_at = now
    session.paused_at = None
    session.last_activity_at = now
    session.duration_seconds = _seconds_between(started, now)
    session.status = "completed"

    record_activity(
        db,
        event_type="session_ended",
        description=f"Ended session '{session.session_name}'",
        occurred_at=now,
        session_id=session.id,
        agent_id=session.agent_id,
        project_id=session.project_id,
        provider_id=session.provider_id,
        duration_seconds=session.active_duration_seconds,
        commit=False,
    )
    db.commit()
    db.refresh(session)
    return session


def session_summary(db: DbSession, session: TrackingSession) -> dict[str, Any]:
    events = db.scalars(select(UsageEvent).where(UsageEvent.session_id == session.id)).all()
    input_tokens = sum(e.input_tokens or 0 for e in events)
    output_tokens = sum(e.output_tokens or 0 for e in events)
    total_tokens = sum(
        e.total_tokens if e.total_tokens is not None else ((e.input_tokens or 0) + (e.output_tokens or 0) if e.input_tokens is not None and e.output_tokens is not None else 0)
        for e in events
    )
    costs_by_currency: dict[str, Decimal] = {}
    unpriced = 0
    for event in events:
        est = estimate_event_cost(event, rate_for_event(db, event))
        if est["status"] == "estimated" and est["currency"]:
            costs_by_currency[est["currency"]] = costs_by_currency.get(est["currency"], Decimal(0)) + est["amount"]
        else:
            unpriced += 1

    now = datetime.now(timezone.utc)
    started = _aware(session.started_at) or now
    elapsed = (
        session.duration_seconds
        if session.duration_seconds is not None
        else _seconds_between(started, now)
    )
    observed_active = session.active_duration_seconds or 0
    if session.status == "active":
        segment_start = _aware(session.last_activity_at) or started
        observed_active += _seconds_between(segment_start, now)

    return {
        "id": session.id,
        "session_identifier": session.session_identifier or f"sess_{session.id}",
        "session_name": session.session_name,
        "status": session.status,
        "project_id": session.project_id,
        "project_name": session.project.name if session.project else None,
        "agent_id": session.agent_id,
        "agent_name": session.agent.name if session.agent else None,
        "provider_name": session.provider.name if session.provider else None,
        "model_name": session.model.model_name if session.model else None,
        "started_at": _aware(session.started_at),
        "paused_at": _aware(session.paused_at),
        "ended_at": _aware(session.ended_at),
        "elapsed_duration_seconds": max(0, elapsed),
        "active_duration_seconds": max(0, observed_active),
        "total_requests": len(events),
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": total_tokens,
        "estimated_costs": [
            {"currency": cur, "amount": format(amt.normalize(), "f")} for cur, amt in sorted(costs_by_currency.items())
        ],
        "unpriced_events": unpriced,
    }


def list_sessions_with_stats(
    db: DbSession,
    *,
    status: str | None = None,
    project_id: int | None = None,
    agent_id: int | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    filters = []
    if status:
        filters.append(TrackingSession.status == status)
    if project_id is not None:
        filters.append(TrackingSession.project_id == project_id)
    if agent_id is not None:
        filters.append(TrackingSession.agent_id == agent_id)

    total = int(db.scalar(select(func.count(TrackingSession.id)).where(*filters)) or 0)
    rows = (
        db.scalars(
            select(TrackingSession)
            .options(
                joinedload(TrackingSession.project),
                joinedload(TrackingSession.agent),
                joinedload(TrackingSession.provider),
                joinedload(TrackingSession.model),
            )
            .where(*filters)
            .order_by(TrackingSession.started_at.desc(), TrackingSession.id.desc())
            .limit(limit)
            .offset(offset)
        )
        .all()
    )
    return {
        "items": [session_summary(db, row) for row in rows],
        "total": total,
        "limit": limit,
        "offset": offset,
    }
