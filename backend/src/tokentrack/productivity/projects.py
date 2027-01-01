"""Project management and project-level intelligence service."""
from __future__ import annotations

import re
from datetime import datetime, timezone
from decimal import Decimal
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession, joinedload

from tokentrack.models import Project, Session as TrackingSession, UsageEvent
from tokentrack.productivity.activity import record_activity
from tokentrack.services import estimate_event_cost, rate_for_event


def _slugify(value: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", value.casefold()).strip("-")
    return slug or "project"


def _aware(value: datetime | None) -> datetime | None:
    if value is not None and (value.tzinfo is None or value.utcoffset() is None):
        return value.replace(tzinfo=timezone.utc)
    return value


def create_project(
    db: DbSession,
    *,
    name: str,
    project_identifier: str | None = None,
    description: str | None = None,
) -> Project:
    clean_name = name.strip()
    if db.scalar(select(Project).where(Project.name == clean_name)) is not None:
        raise ValueError(f"Project '{clean_name}' already exists.")
    identifier = (project_identifier or _slugify(clean_name)).strip()
    if db.scalar(select(Project).where(Project.project_identifier == identifier)) is not None:
        identifier = f"{identifier}-{int(datetime.now(timezone.utc).timestamp())}"

    project = Project(
        name=clean_name,
        project_identifier=identifier,
        description=description.strip() if description else None,
        status="active",
    )
    db.add(project)
    db.commit()
    db.refresh(project)
    return project


def update_project(
    db: DbSession,
    project: Project,
    *,
    name: str | None = None,
    description: str | None = None,
    status: str | None = None,
) -> Project:
    if name is not None and name.strip():
        clean = name.strip()
        existing = db.scalar(select(Project).where(Project.name == clean, Project.id != project.id))
        if existing is not None:
            raise ValueError(f"Project '{clean}' already exists.")
        project.name = clean
    if description is not None:
        project.description = description.strip() or None
    if status is not None and status in ("active", "archived"):
        project.status = status
    db.commit()
    db.refresh(project)
    return project


def delete_project_preserving_history(db: DbSession, project: Project) -> None:
    """Delete a project while preserving all historical usage events and sessions (project_id -> NULL)."""
    db.query(UsageEvent).filter(UsageEvent.project_id == project.id).update({"project_id": None})
    db.query(TrackingSession).filter(TrackingSession.project_id == project.id).update({"project_id": None})
    db.delete(project)
    db.commit()


def assign_to_project(
    db: DbSession,
    project: Project,
    *,
    session_ids: list[int] | None = None,
    event_ids: list[int] | None = None,
) -> dict[str, int]:
    sessions_updated = 0
    events_updated = 0
    if session_ids:
        sessions_updated = db.query(TrackingSession).filter(TrackingSession.id.in_(session_ids)).update(
            {"project_id": project.id}, synchronize_session=False
        )
    if event_ids:
        events_updated = db.query(UsageEvent).filter(UsageEvent.id.in_(event_ids)).update(
            {"project_id": project.id}, synchronize_session=False
        )
    record_activity(
        db,
        event_type="project_assigned",
        description=f"Assigned {sessions_updated} session(s) and {events_updated} event(s) to project '{project.name}'",
        project_id=project.id,
        metadata={"sessions_updated": sessions_updated, "events_updated": events_updated},
        commit=False,
    )
    db.commit()
    return {"sessions_updated": sessions_updated, "events_updated": events_updated}


def project_summary(
    db: DbSession,
    project: Project,
    *,
    start_at: datetime | None = None,
    end_at: datetime | None = None,
) -> dict[str, Any]:
    event_q = (
        select(UsageEvent)
        .options(joinedload(UsageEvent.agent))
        .where(UsageEvent.project_id == project.id)
    )
    session_q = (
        select(TrackingSession)
        .options(joinedload(TrackingSession.agent))
        .where(TrackingSession.project_id == project.id)
    )
    if start_at is not None:
        s_utc = start_at.astimezone(timezone.utc)
        event_q = event_q.where(UsageEvent.started_at >= s_utc)
        session_q = session_q.where(TrackingSession.started_at >= s_utc)
    if end_at is not None:
        e_utc = end_at.astimezone(timezone.utc)
        event_q = event_q.where(UsageEvent.started_at <= e_utc)
        session_q = session_q.where(TrackingSession.started_at <= e_utc)

    events = db.scalars(event_q).all()
    sessions = db.scalars(session_q).all()

    input_tokens = sum(e.input_tokens or 0 for e in events)
    output_tokens = sum(e.output_tokens or 0 for e in events)
    total_tokens = sum(
        e.total_tokens if e.total_tokens is not None else ((e.input_tokens or 0) + (e.output_tokens or 0) if e.input_tokens is not None and e.output_tokens is not None else 0)
        for e in events
    )
    agents = sorted({e.agent.name for e in events if e.agent} | {s.agent.name for s in sessions if s.agent})
    active_duration_seconds = sum(max(0, s.active_duration_seconds or 0) for s in sessions)

    costs_by_currency: dict[str, Decimal] = {}
    unpriced_events = 0
    for event in events:
        est = estimate_event_cost(event, rate_for_event(db, event))
        if est["status"] == "estimated" and est["currency"]:
            costs_by_currency[est["currency"]] = costs_by_currency.get(est["currency"], Decimal(0)) + est["amount"]
        else:
            unpriced_events += 1

    return {
        "id": project.id,
        "name": project.name,
        "project_identifier": project.project_identifier or _slugify(project.name),
        "description": project.description,
        "status": project.status,
        "created_at": _aware(project.created_at),
        "updated_at": _aware(project.updated_at),
        "associated_agents": agents,
        "session_count": len(sessions),
        "total_requests": len(events),
        "input_tokens": input_tokens,
        "output_tokens": output_tokens,
        "total_tokens": total_tokens,
        "active_duration_seconds": active_duration_seconds,
        "estimated_costs": [
            {"currency": cur, "amount": format(amt.normalize(), "f")} for cur, amt in sorted(costs_by_currency.items())
        ],
        "unpriced_events": unpriced_events,
    }


def list_projects_with_stats(
    db: DbSession,
    *,
    start_at: datetime | None = None,
    end_at: datetime | None = None,
) -> list[dict[str, Any]]:
    projects = db.scalars(select(Project).order_by(Project.created_at.desc())).all()
    items = [project_summary(db, project, start_at=start_at, end_at=end_at) for project in projects]

    # Include unassigned bucket summary if any unassigned events/sessions exist
    unassigned_events = db.scalars(select(UsageEvent).where(UsageEvent.project_id.is_(None))).all()
    unassigned_sessions = db.scalars(select(TrackingSession).where(TrackingSession.project_id.is_(None))).all()
    if unassigned_events or unassigned_sessions:
        items.append(
            {
                "id": None,
                "name": "Unassigned",
                "project_identifier": "unassigned",
                "description": "Usage events and sessions not assigned to a project.",
                "status": "active",
                "created_at": None,
                "updated_at": None,
                "associated_agents": [],
                "session_count": len(unassigned_sessions),
                "total_requests": len(unassigned_events),
                "input_tokens": sum(e.input_tokens or 0 for e in unassigned_events),
                "output_tokens": sum(e.output_tokens or 0 for e in unassigned_events),
                "total_tokens": sum(e.total_tokens or 0 for e in unassigned_events),
                "active_duration_seconds": sum(max(0, s.active_duration_seconds or 0) for s in unassigned_sessions),
                "estimated_costs": [],
                "unpriced_events": len(unassigned_events),
            }
        )
    return items
