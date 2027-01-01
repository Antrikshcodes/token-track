"""Chronological activity event recording and filtering."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession, joinedload

from tokentrack.models import ActivityEvent


def _aware(value: datetime | None) -> datetime | None:
    if value is not None and (value.tzinfo is None or value.utcoffset() is None):
        return value.replace(tzinfo=timezone.utc)
    return value


def record_activity(
    db: DbSession,
    *,
    event_type: str,
    description: str,
    occurred_at: datetime | None = None,
    session_id: int | None = None,
    agent_id: int | None = None,
    project_id: int | None = None,
    provider_id: int | None = None,
    duration_seconds: int | None = None,
    metadata: dict[str, Any] | None = None,
    commit: bool = True,
) -> ActivityEvent:
    """Record an activity event, avoiding duplicate entries when dedupe_ref is provided."""
    meta = dict(metadata or {})
    dedupe_ref = meta.get("dedupe_ref")
    if isinstance(dedupe_ref, str) and dedupe_ref:
        existing = db.scalars(
            select(ActivityEvent)
            .where(ActivityEvent.event_type == event_type)
            .order_by(ActivityEvent.id.desc())
            .limit(50)
        ).all()
        for item in existing:
            if isinstance(item.event_metadata, dict) and item.event_metadata.get("dedupe_ref") == dedupe_ref:
                return item

    ts = (occurred_at or datetime.now(timezone.utc)).astimezone(timezone.utc)
    activity = ActivityEvent(
        session_id=session_id,
        agent_id=agent_id,
        project_id=project_id,
        provider_id=provider_id,
        event_type=event_type,
        description=description[:500],
        occurred_at=ts,
        duration_seconds=max(0, duration_seconds) if duration_seconds is not None else None,
        event_metadata=meta,
    )
    db.add(activity)
    if commit:
        db.commit()
        db.refresh(activity)
    else:
        db.flush()
    return activity


def list_activities(
    db: DbSession,
    *,
    start_at: datetime | None = None,
    end_at: datetime | None = None,
    project_id: int | None = None,
    agent_id: int | None = None,
    provider_id: int | None = None,
    session_id: int | None = None,
    event_type: str | None = None,
    limit: int = 50,
    offset: int = 0,
) -> dict[str, Any]:
    filters = []
    if start_at is not None:
        filters.append(ActivityEvent.occurred_at >= start_at.astimezone(timezone.utc))
    if end_at is not None:
        filters.append(ActivityEvent.occurred_at <= end_at.astimezone(timezone.utc))
    if project_id is not None:
        filters.append(ActivityEvent.project_id == project_id)
    if agent_id is not None:
        filters.append(ActivityEvent.agent_id == agent_id)
    if provider_id is not None:
        filters.append(ActivityEvent.provider_id == provider_id)
    if session_id is not None:
        filters.append(ActivityEvent.session_id == session_id)
    if event_type:
        filters.append(ActivityEvent.event_type == event_type)

    total = int(db.scalar(select(func.count(ActivityEvent.id)).where(*filters)) or 0)
    rows = (
        db.scalars(
            select(ActivityEvent)
            .options(
                joinedload(ActivityEvent.agent),
                joinedload(ActivityEvent.project),
                joinedload(ActivityEvent.provider),
                joinedload(ActivityEvent.session),
            )
            .where(*filters)
            .order_by(ActivityEvent.occurred_at.desc(), ActivityEvent.id.desc())
            .limit(limit)
            .offset(offset)
        )
        .all()
    )
    items = [
        {
            "id": row.id,
            "event_type": row.event_type,
            "description": row.description,
            "occurred_at": _aware(row.occurred_at),
            "duration_seconds": row.duration_seconds,
            "session_id": row.session_id,
            "session_name": row.session.session_name if row.session else None,
            "agent_id": row.agent_id,
            "agent_name": row.agent.name if row.agent else None,
            "project_id": row.project_id,
            "project_name": row.project.name if row.project else None,
            "provider_id": row.provider_id,
            "provider_name": row.provider.name if row.provider else None,
            "metadata": row.event_metadata or {},
        }
        for row in rows
    ]
    return {"items": items, "total": total, "limit": limit, "offset": offset}
