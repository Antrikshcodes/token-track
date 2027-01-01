"""FastAPI router for Phase 5 agents, projects, sessions, activity, and time intelligence."""
from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session as DbSession

from tokentrack.database import get_session
from tokentrack.models import Agent, Project, Session as TrackingSession
from tokentrack.productivity.activity import list_activities
from tokentrack.productivity.agents import agent_summary, create_agent, list_agents_with_stats, update_agent
from tokentrack.productivity.projects import (
    assign_to_project,
    create_project,
    delete_project_preserving_history,
    list_projects_with_stats,
    project_summary,
    update_project,
)
from tokentrack.productivity.sessions import (
    end_session,
    list_sessions_with_stats,
    pause_session,
    resume_session,
    session_summary,
    start_session,
)
from tokentrack.productivity.time_analytics import time_intelligence

router = APIRouter(tags=["productivity"])


def _validate_range(start_at: datetime | None, end_at: datetime | None) -> None:
    for name, value in (("start_at", start_at), ("end_at", end_at)):
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise HTTPException(
                status_code=422,
                detail={"code": "invalid_timestamp", "message": f"{name} must include a timezone offset"},
            )
    if start_at and end_at and start_at > end_at:
        raise HTTPException(
            status_code=422,
            detail={"code": "invalid_date_range", "message": "start_at must be at or before end_at"},
        )


class AgentCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    agent_type: str = Field(default="custom", min_length=1, max_length=60)
    agent_identifier: str | None = Field(default=None, min_length=1, max_length=160)
    provider: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=1000)


class AgentUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=120)
    agent_type: str | None = Field(default=None, min_length=1, max_length=60)
    provider: str | None = Field(default=None, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    status: str | None = Field(default=None, min_length=1, max_length=30)


class ProjectCreateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=160)
    project_identifier: str | None = Field(default=None, min_length=1, max_length=180)
    description: str | None = Field(default=None, max_length=1000)


class ProjectUpdateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=160)
    description: str | None = Field(default=None, max_length=1000)
    status: Literal["active", "archived"] | None = None


class ProjectAssignRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_ids: list[int] = Field(default_factory=list)
    event_ids: list[int] = Field(default_factory=list)


class SessionStartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    session_name: str | None = Field(default=None, max_length=180)
    project_id: int | None = Field(default=None, gt=0)
    agent_id: int | None = Field(default=None, gt=0)
    provider: str | None = Field(default=None, max_length=120)
    model: str | None = Field(default=None, max_length=180)


# --- Agents ---

@router.get("/api/agents")
def list_agents(start_at: datetime | None = None, end_at: datetime | None = None, db: DbSession = Depends(get_session)):
    _validate_range(start_at, end_at)
    return list_agents_with_stats(db, start_at=start_at, end_at=end_at)


@router.post("/api/agents", status_code=status.HTTP_201_CREATED)
def create_agent_endpoint(body: AgentCreateRequest, db: DbSession = Depends(get_session)):
    try:
        agent = create_agent(
            db,
            name=body.name,
            agent_type=body.agent_type,
            agent_identifier=body.agent_identifier,
            provider_name=body.provider,
            description=body.description,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail={"code": "agent_exists", "message": str(exc)}) from exc
    return agent_summary(db, agent)


@router.patch("/api/agents/{agent_id}")
def update_agent_endpoint(agent_id: int, body: AgentUpdateRequest, db: DbSession = Depends(get_session)):
    agent = db.get(Agent, agent_id)
    if agent is None:
        raise HTTPException(status_code=404, detail={"code": "agent_not_found", "message": "Agent not found"})
    updated = update_agent(
        db,
        agent,
        name=body.name,
        agent_type=body.agent_type,
        provider_name=body.provider,
        description=body.description,
        status=body.status,
    )
    return agent_summary(db, updated)


@router.get("/api/analytics/agents")
def analytics_agents(start_at: datetime | None = None, end_at: datetime | None = None, db: DbSession = Depends(get_session)):
    _validate_range(start_at, end_at)
    return list_agents_with_stats(db, start_at=start_at, end_at=end_at)


# --- Projects ---

@router.get("/api/projects")
def list_projects(start_at: datetime | None = None, end_at: datetime | None = None, db: DbSession = Depends(get_session)):
    _validate_range(start_at, end_at)
    return list_projects_with_stats(db, start_at=start_at, end_at=end_at)


@router.post("/api/projects", status_code=status.HTTP_201_CREATED)
def create_project_endpoint(body: ProjectCreateRequest, db: DbSession = Depends(get_session)):
    try:
        project = create_project(
            db,
            name=body.name,
            project_identifier=body.project_identifier,
            description=body.description,
        )
    except ValueError as exc:
        raise HTTPException(status_code=409, detail={"code": "project_exists", "message": str(exc)}) from exc
    return project_summary(db, project)


@router.patch("/api/projects/{project_id}")
def update_project_endpoint(project_id: int, body: ProjectUpdateRequest, db: DbSession = Depends(get_session)):
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail={"code": "project_not_found", "message": "Project not found"})
    try:
        updated = update_project(db, project, name=body.name, description=body.description, status=body.status)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail={"code": "project_exists", "message": str(exc)}) from exc
    return project_summary(db, updated)


@router.delete("/api/projects/{project_id}")
def delete_project_endpoint(project_id: int, db: DbSession = Depends(get_session)):
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail={"code": "project_not_found", "message": "Project not found"})
    delete_project_preserving_history(db, project)
    return {"deleted": True, "project_id": project_id}


@router.post("/api/projects/{project_id}/assign")
def assign_project_endpoint(project_id: int, body: ProjectAssignRequest, db: DbSession = Depends(get_session)):
    project = db.get(Project, project_id)
    if project is None:
        raise HTTPException(status_code=404, detail={"code": "project_not_found", "message": "Project not found"})
    return assign_to_project(db, project, session_ids=body.session_ids, event_ids=body.event_ids)


# --- Sessions ---

@router.get("/api/sessions")
def list_sessions_endpoint(
    status: str | None = None,
    project_id: int | None = Query(default=None, gt=0),
    agent_id: int | None = Query(default=None, gt=0),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: DbSession = Depends(get_session),
):
    return list_sessions_with_stats(db, status=status, project_id=project_id, agent_id=agent_id, limit=limit, offset=offset)


@router.post("/api/sessions/start", status_code=status.HTTP_201_CREATED)
def start_session_endpoint(body: SessionStartRequest | None = None, db: DbSession = Depends(get_session)):
    req = body or SessionStartRequest()
    try:
        session = start_session(
            db,
            session_name=req.session_name,
            project_id=req.project_id,
            agent_id=req.agent_id,
            provider_name=req.provider,
            model_name=req.model,
        )
    except LookupError as exc:
        raise HTTPException(status_code=422, detail={"code": "invalid_reference", "message": str(exc)}) from exc
    return session_summary(db, session)


@router.post("/api/sessions/{session_id}/pause")
def pause_session_endpoint(session_id: int, db: DbSession = Depends(get_session)):
    session = db.get(TrackingSession, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail={"code": "session_not_found", "message": "Session not found"})
    try:
        updated = pause_session(db, session)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail={"code": "invalid_session_state", "message": str(exc)}) from exc
    return session_summary(db, updated)


@router.post("/api/sessions/{session_id}/resume")
def resume_session_endpoint(session_id: int, db: DbSession = Depends(get_session)):
    session = db.get(TrackingSession, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail={"code": "session_not_found", "message": "Session not found"})
    try:
        updated = resume_session(db, session)
    except ValueError as exc:
        raise HTTPException(status_code=409, detail={"code": "invalid_session_state", "message": str(exc)}) from exc
    return session_summary(db, updated)


@router.post("/api/sessions/{session_id}/end")
def end_session_endpoint(session_id: int, db: DbSession = Depends(get_session)):
    session = db.get(TrackingSession, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail={"code": "session_not_found", "message": "Session not found"})
    updated = end_session(db, session)
    return session_summary(db, updated)


@router.get("/api/analytics/sessions")
def analytics_sessions(
    status: str | None = None,
    project_id: int | None = Query(default=None, gt=0),
    agent_id: int | None = Query(default=None, gt=0),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: DbSession = Depends(get_session),
):
    return list_sessions_with_stats(db, status=status, project_id=project_id, agent_id=agent_id, limit=limit, offset=offset)


# --- Activity & Time Intelligence ---

@router.get("/api/activity")
def list_activity_endpoint(
    start_at: datetime | None = None,
    end_at: datetime | None = None,
    project_id: int | None = Query(default=None, gt=0),
    agent_id: int | None = Query(default=None, gt=0),
    provider_id: int | None = Query(default=None, gt=0),
    session_id: int | None = Query(default=None, gt=0),
    event_type: str | None = None,
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: DbSession = Depends(get_session),
):
    _validate_range(start_at, end_at)
    return list_activities(
        db,
        start_at=start_at,
        end_at=end_at,
        project_id=project_id,
        agent_id=agent_id,
        provider_id=provider_id,
        session_id=session_id,
        event_type=event_type,
        limit=limit,
        offset=offset,
    )


@router.get("/api/analytics/time")
def analytics_time(start_at: datetime | None = None, end_at: datetime | None = None, db: DbSession = Depends(get_session)):
    _validate_range(start_at, end_at)
    return time_intelligence(db, start_at=start_at, end_at=end_at)
