"""CSV and JSON data export services for usage, analytics, budgets, and alerts."""
from __future__ import annotations

import csv
import io
import json
from datetime import datetime, timezone
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession, joinedload

from tokentrack import analytics as core_analytics
from tokentrack.models import UsageEvent
from tokentrack.phase7.budgets import list_budgets_with_status
from tokentrack.phase7.notifications import list_notifications
from tokentrack.productivity.agents import list_agents_with_stats
from tokentrack.productivity.projects import list_projects_with_stats
from tokentrack.productivity.sessions import list_sessions_with_stats
from tokentrack.services import event_public_id

ExportDataset = Literal[
    "usage_events",
    "providers",
    "models",
    "projects",
    "agents",
    "sessions",
    "budgets",
    "notifications",
]
ExportFormat = Literal["csv", "json"]


def _rows_for_dataset(
    db: DbSession,
    dataset: ExportDataset,
    *,
    start_at: datetime | None = None,
    end_at: datetime | None = None,
    provider: str | None = None,
    model: str | None = None,
    agent: str | None = None,
    project_id: int | None = None,
    tracking_source: str | None = None,
    accuracy_status: str | None = None,
) -> list[dict[str, Any]]:
    if dataset == "usage_events":
        query = select(UsageEvent).options(
            joinedload(UsageEvent.provider),
            joinedload(UsageEvent.model),
            joinedload(UsageEvent.agent),
            joinedload(UsageEvent.project),
        )
        if start_at is not None:
            query = query.where(UsageEvent.started_at >= start_at.astimezone(timezone.utc))
        if end_at is not None:
            query = query.where(UsageEvent.started_at <= end_at.astimezone(timezone.utc))
        if provider:
            query = query.where(UsageEvent.provider.has(name=provider))
        if model:
            query = query.where(UsageEvent.model.has(model_name=model))
        if agent:
            query = query.where(UsageEvent.agent.has(name=agent))
        if project_id is not None:
            query = query.where(UsageEvent.project_id == project_id)
        if tracking_source:
            query = query.where(UsageEvent.tracking_source == tracking_source)
        if accuracy_status:
            query = query.where(UsageEvent.accuracy_status == accuracy_status)

        events = db.scalars(query.order_by(UsageEvent.started_at.desc())).all()
        return [
            {
                "event_id": event_public_id(e),
                "provider": e.provider.name if e.provider else None,
                "model": e.model.model_name if e.model else None,
                "agent": e.agent.name if e.agent else None,
                "project": e.project.name if e.project else None,
                "session_id": e.session_id,
                "input_tokens": e.input_tokens,
                "output_tokens": e.output_tokens,
                "cached_tokens": e.cached_tokens,
                "reasoning_tokens": e.reasoning_tokens,
                "total_tokens": e.total_tokens,
                "inference_duration_ms": e.inference_duration_ms,
                "started_at": e.started_at.isoformat(),
                "completed_at": e.completed_at.isoformat() if e.completed_at else None,
                "tracking_source": e.tracking_source,
                "accuracy_status": e.accuracy_status,
            }
            for e in events
        ]

    if dataset == "providers":
        return core_analytics.providers(db, start_at, end_at)
    if dataset == "models":
        return core_analytics.models(db, start_at, end_at)
    if dataset == "projects":
        return list_projects_with_stats(db, start_at=start_at, end_at=end_at)
    if dataset == "agents":
        return list_agents_with_stats(db, start_at=start_at, end_at=end_at)
    if dataset == "sessions":
        return list_sessions_with_stats(db, limit=200)["items"]
    if dataset == "budgets":
        return list_budgets_with_status(db)
    if dataset == "notifications":
        return list_notifications(db, include_dismissed=True, limit=200)["items"]
    raise ValueError(f"Unsupported export dataset: {dataset}")


def generate_export(
    db: DbSession,
    *,
    dataset: ExportDataset,
    fmt: ExportFormat,
    start_at: datetime | None = None,
    end_at: datetime | None = None,
    provider: str | None = None,
    model: str | None = None,
    agent: str | None = None,
    project_id: int | None = None,
    tracking_source: str | None = None,
    accuracy_status: str | None = None,
) -> tuple[str, str]:
    """Return (serialized_content, media_type) for the requested dataset and format."""
    rows = _rows_for_dataset(
        db,
        dataset,
        start_at=start_at,
        end_at=end_at,
        provider=provider,
        model=model,
        agent=agent,
        project_id=project_id,
        tracking_source=tracking_source,
        accuracy_status=accuracy_status,
    )

    if fmt == "json":
        return json.dumps({"dataset": dataset, "count": len(rows), "items": rows}, indent=2, default=str), "application/json"

    output = io.StringIO()
    if not rows:
        return "", "text/csv"

    fieldnames = list(rows[0].keys())
    writer = csv.DictWriter(output, fieldnames=fieldnames)
    writer.writeheader()
    for row in rows:
        flat = {}
        for k, v in row.items():
            if isinstance(v, (dict, list)):
                cell = json.dumps(v, default=str)
            elif isinstance(v, datetime):
                cell = v.isoformat()
            else:
                cell = v
            if isinstance(cell, str) and cell and cell[0] in ("=", "+", "-", "@", "\t", "\r"):
                cell = "'" + cell
            flat[k] = cell
        writer.writerow(flat)
    return output.getvalue(), "text/csv"
