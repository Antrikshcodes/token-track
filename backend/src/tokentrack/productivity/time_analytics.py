"""Time intelligence and cross-workflow analytics engine."""
from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession, joinedload

from tokentrack.analytics import costs as analytics_costs
from tokentrack.models import Session as TrackingSession, UsageEvent
from tokentrack.productivity.agents import list_agents_with_stats
from tokentrack.productivity.projects import list_projects_with_stats


def _aware(value: datetime | None) -> datetime | None:
    if value is not None and (value.tzinfo is None or value.utcoffset() is None):
        return value.replace(tzinfo=timezone.utc)
    return value


def time_intelligence(
    db: DbSession,
    *,
    start_at: datetime | None = None,
    end_at: datetime | None = None,
) -> dict[str, Any]:
    session_q = select(TrackingSession)
    event_q = select(UsageEvent).options(joinedload(UsageEvent.project), joinedload(UsageEvent.agent))
    if start_at is not None:
        s_utc = start_at.astimezone(timezone.utc)
        session_q = session_q.where(TrackingSession.started_at >= s_utc)
        event_q = event_q.where(UsageEvent.started_at >= s_utc)
    if end_at is not None:
        e_utc = end_at.astimezone(timezone.utc)
        session_q = session_q.where(TrackingSession.started_at <= e_utc)
        event_q = event_q.where(UsageEvent.started_at <= e_utc)

    sessions = db.scalars(session_q).all()
    events = db.scalars(event_q).all()

    now = datetime.now(timezone.utc)
    total_elapsed = 0
    total_active = 0
    daily_sessions: dict[str, dict[str, int]] = defaultdict(lambda: {"sessions": 0, "active_seconds": 0, "elapsed_seconds": 0})

    for s in sessions:
        started = _aware(s.started_at) or now
        elapsed = s.duration_seconds if s.duration_seconds is not None else max(0, int((now - started).total_seconds()))
        active = max(0, s.active_duration_seconds or 0)
        if s.status == "active":
            last_act = _aware(s.last_activity_at) or started
            active += max(0, int((now - last_act).total_seconds()))
        total_elapsed += max(0, elapsed)
        total_active += max(0, active)

        day_key = started.date().isoformat()
        daily_sessions[day_key]["sessions"] += 1
        daily_sessions[day_key]["active_seconds"] += active
        daily_sessions[day_key]["elapsed_seconds"] += elapsed

    session_count = len(sessions)
    avg_duration = (total_elapsed / session_count) if session_count else 0.0
    avg_active_duration = (total_active / session_count) if session_count else 0.0

    session_ids = {s.id for s in sessions}
    session_events = [e for e in events if e.session_id in session_ids] if session_ids else []
    avg_requests_per_session = (len(session_events) / session_count) if session_count else 0.0

    total_tokens = sum(
        e.total_tokens if e.total_tokens is not None else ((e.input_tokens or 0) + (e.output_tokens or 0) if e.input_tokens is not None and e.output_tokens is not None else 0)
        for e in events
    )
    session_tokens = sum(
        e.total_tokens if e.total_tokens is not None else ((e.input_tokens or 0) + (e.output_tokens or 0) if e.input_tokens is not None and e.output_tokens is not None else 0)
        for e in session_events
    )
    tokens_per_session = (session_tokens / session_count) if session_count else 0.0
    tokens_per_active_hour = (total_tokens / (total_active / 3600.0)) if total_active >= 60 else None

    by_hour: dict[int, dict[str, int]] = {h: {"hour": h, "requests": 0, "tokens": 0} for h in range(24)}
    by_day: dict[str, dict[str, Any]] = defaultdict(lambda: {"date": "", "requests": 0, "tokens": 0, "sessions": 0, "active_seconds": 0})
    for day_key, s_info in daily_sessions.items():
        by_day[day_key]["date"] = day_key
        by_day[day_key]["sessions"] = s_info["sessions"]
        by_day[day_key]["active_seconds"] = s_info["active_seconds"]

    for ev in events:
        ts = _aware(ev.started_at) or now
        tok = ev.total_tokens if ev.total_tokens is not None else ((ev.input_tokens or 0) + (ev.output_tokens or 0) if ev.input_tokens is not None and ev.output_tokens is not None else 0)
        by_hour[ts.hour]["requests"] += 1
        by_hour[ts.hour]["tokens"] += tok
        d_key = ts.date().isoformat()
        by_day[d_key]["date"] = d_key
        by_day[d_key]["requests"] += 1
        by_day[d_key]["tokens"] += tok

    return {
        "summary": {
            "session_count": session_count,
            "total_elapsed_duration_seconds": total_elapsed,
            "total_observed_active_seconds": total_active,
            "average_session_duration_seconds": round(avg_duration, 1),
            "average_active_duration_seconds": round(avg_active_duration, 1),
            "average_requests_per_session": round(avg_requests_per_session, 2),
            "tokens_per_session": round(tokens_per_session, 1),
            "tokens_per_active_hour": round(tokens_per_active_hour, 1) if tokens_per_active_hour is not None else None,
            "total_requests": len(events),
            "total_tokens": total_tokens,
        },
        "usage_by_hour": list(by_hour.values()),
        "usage_by_day": [by_day[k] for k in sorted(by_day.keys())],
        "projects": list_projects_with_stats(db, start_at=start_at, end_at=end_at),
        "agents": list_agents_with_stats(db, start_at=start_at, end_at=end_at),
        "costs": analytics_costs(db, start_at=start_at, end_at=end_at),
    }
