"""Automated tests for Phase 5 agents, projects, sessions, activity, and time intelligence."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

from sqlalchemy import func, select

from tokentrack.models import ActivityEvent, CostRate, Provider, UsageEvent
from tokentrack.productivity.activity import list_activities, record_activity
from tokentrack.productivity.sessions import end_session, pause_session, resume_session, start_session
from tokentrack.schemas import UsageEventCreate
from tokentrack.services import ingest_event


def test_agent_and_project_crud_and_history_preservation(client, db_session):
    # Create agent
    ag_res = client.post(
        "/api/agents",
        json={"name": "Claude Code", "agent_type": "coding", "provider": "Anthropic", "description": "CLI coding agent"},
    )
    assert ag_res.status_code == 201
    agent_id = ag_res.json()["id"]

    # Duplicate agent rejected
    dup_ag = client.post("/api/agents", json={"name": "Claude Code", "agent_type": "coding"})
    assert dup_ag.status_code == 409

    # Update agent
    upd_ag = client.patch(f"/api/agents/{agent_id}", json={"description": "Updated CLI agent"})
    assert upd_ag.status_code == 200
    assert upd_ag.json()["description"] == "Updated CLI agent"

    # Create project
    proj_res = client.post("/api/projects", json={"name": "TokenTrack Core", "description": "Main repo"})
    assert proj_res.status_code == 201
    project_id = proj_res.json()["id"]

    # Record a usage event linked to agent & project
    ev, created = ingest_event(
        db_session,
        UsageEventCreate(
            event_id="p5-ev-1",
            provider="Anthropic",
            model="claude-sonnet-4",
            agent="Claude Code",
            project_id=project_id,
            input_tokens=500,
            output_tokens=200,
            started_at=datetime(2026, 6, 10, 14, 0, 0, tzinfo=timezone.utc),
            tracking_source="anthropic_api",
            accuracy_status="verified",
        ),
    )
    assert created is True

    # Add explicit cost rate
    prov = db_session.scalar(select(Provider).where(Provider.name == "Anthropic"))
    db_session.add(
        CostRate(
            provider_id=prov.id,
            model_id=None,
            input_price_per_million=Decimal("3.00"),
            output_price_per_million=Decimal("15.00"),
            currency="USD",
            effective_from=datetime(2025, 1, 1, tzinfo=timezone.utc),
        )
    )
    db_session.commit()

    # Check project & agent analytics
    projects = client.get("/api/projects").json()
    core_proj = next(p for p in projects if p["id"] == project_id)
    assert core_proj["total_tokens"] == 700
    assert core_proj["total_requests"] == 1
    assert core_proj["estimated_costs"] == [{"currency": "USD", "amount": "0.0045"}]

    agents = client.get("/api/analytics/agents").json()
    cc_agent = next(a for a in agents if a["name"] == "Claude Code")
    assert cc_agent["total_tokens"] == 700
    assert cc_agent["estimated_costs"] == [{"currency": "USD", "amount": "0.0045"}]

    # Delete project -> historical usage event MUST be preserved with project_id=None
    del_res = client.delete(f"/api/projects/{project_id}")
    assert del_res.status_code == 200
    preserved = db_session.get(UsageEvent, ev.id)
    assert preserved is not None
    assert preserved.project_id is None


def test_session_lifecycle_pause_resume_and_duration(db_session, client):
    t0 = datetime(2026, 6, 10, 10, 0, 0, tzinfo=timezone.utc)
    sess = start_session(db_session, session_name="Deep Work", started_at=t0)
    assert sess.status == "active"

    # Active for 10 minutes, then paused for 5 minutes, then resumed for 15 minutes
    sess = pause_session(db_session, sess, at=t0 + timedelta(minutes=10))
    assert sess.status == "paused"
    assert sess.active_duration_seconds == 600

    sess = resume_session(db_session, sess, at=t0 + timedelta(minutes=15))
    assert sess.status == "active"

    sess = end_session(db_session, sess, at=t0 + timedelta(minutes=30))
    assert sess.status == "completed"
    # Elapsed = 30m (1800s), Observed active = 10m + 15m = 25m (1500s)
    assert sess.duration_seconds == 1800
    assert sess.active_duration_seconds == 1500

    # Link a usage event and check session API
    ingest_event(
        db_session,
        UsageEventCreate(
            event_id="sess-ev-1",
            provider="OpenAI",
            model="gpt-4o",
            session_id=sess.id,
            input_tokens=100,
            output_tokens=50,
            started_at=t0 + timedelta(minutes=20),
            tracking_source="openai_api",
            accuracy_status="verified",
        ),
    )
    sess_list = client.get("/api/analytics/sessions").json()
    assert sess_list["total"] == 1
    assert sess_list["items"][0]["total_tokens"] == 150
    assert sess_list["items"][0]["active_duration_seconds"] == 1500
    assert sess_list["items"][0]["elapsed_duration_seconds"] == 1800


def test_activity_deduplication_filtering_and_time_intelligence(db_session, client):
    t0 = datetime(2026, 6, 11, 9, 0, 0, tzinfo=timezone.utc)
    proj = client.post("/api/projects", json={"name": "TimeProj"}).json()
    sess = start_session(db_session, session_name="Morning Sprint", project_id=proj["id"], started_at=t0)

    # Deduplicated activity
    record_activity(
        db_session,
        event_type="agent_invoked",
        description="Invoked planner",
        occurred_at=t0 + timedelta(minutes=1),
        session_id=sess.id,
        project_id=proj["id"],
        metadata={"dedupe_ref": "invoke:1"},
    )
    record_activity(
        db_session,
        event_type="agent_invoked",
        description="Invoked planner duplicate",
        occurred_at=t0 + timedelta(minutes=1),
        session_id=sess.id,
        project_id=proj["id"],
        metadata={"dedupe_ref": "invoke:1"},
    )
    assert db_session.scalar(select(func.count(ActivityEvent.id)).where(ActivityEvent.event_type == "agent_invoked")) == 1

    end_session(db_session, sess, at=t0 + timedelta(minutes=30))

    ingest_event(
        db_session,
        UsageEventCreate(
            event_id="ti-ev-1",
            provider="Google Gemini",
            model="gemini-2.5-flash",
            project_id=proj["id"],
            session_id=sess.id,
            input_tokens=300,
            output_tokens=150,
            started_at=t0 + timedelta(minutes=10),
            tracking_source="gemini_api",
            accuracy_status="verified",
        ),
    )

    act_res = client.get(f"/api/activity?project_id={proj['id']}&event_type=session_started").json()
    assert act_res["total"] == 1

    ti = client.get("/api/analytics/time").json()
    assert ti["summary"]["session_count"] == 1
    assert ti["summary"]["total_observed_active_seconds"] == 1800
    assert ti["summary"]["tokens_per_session"] == 450.0
    assert ti["summary"]["tokens_per_active_hour"] == 900.0
    assert ti["usage_by_hour"][9]["tokens"] == 450
