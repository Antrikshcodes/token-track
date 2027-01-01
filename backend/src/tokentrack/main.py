from contextlib import asynccontextmanager
from datetime import datetime, timezone

from fastapi import Depends, FastAPI, HTTPException, Query, status
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as DbSession, joinedload

from tokentrack import analytics
from tokentrack.config import settings
from tokentrack.database import database_ready, get_session
from tokentrack.models import CostRate, Model, Provider, UsageEvent
from tokentrack.ollama.router import ollama_monitor, router as ollama_router
from tokentrack.integrations.router import router as providers_router
from tokentrack.productivity.router import router as productivity_router
from tokentrack.proxy.router import router as proxy_router
from tokentrack.capture_router import router as capture_router
from tokentrack.phase7.router import router as phase7_router
from tokentrack.schemas import CostRateCreate, DeleteResult, UsageEventCreate, UsageEventPage, UsageEventRead
from tokentrack.services import estimate_event_cost, event_public_id, ingest_event, rate_for_event


@asynccontextmanager
async def lifespan(_app: FastAPI):
    if settings.ollama_monitor_enabled:
        ollama_monitor.start()
    try:
        yield
    finally:
        ollama_monitor.stop()


app = FastAPI(title="TokenTrack API", version="0.3.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:3000", "http://127.0.0.1:3000"], allow_credentials=False, allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Content-Type"])
app.include_router(ollama_router)
app.include_router(providers_router)
app.include_router(productivity_router)
app.include_router(proxy_router)
app.include_router(capture_router)
app.include_router(phase7_router)


@app.get("/api/health", tags=["system"])
def health() -> dict[str, str | bool]:
    ready = database_ready()
    return {"status": "ok" if ready else "degraded", "database_ready": ready}


def _validate_range(start_at: datetime | None, end_at: datetime | None) -> None:
    for name, value in (("start_at", start_at), ("end_at", end_at)):
        if value is not None and (value.tzinfo is None or value.utcoffset() is None):
            raise HTTPException(status_code=422, detail={"code": "invalid_timestamp", "message": f"{name} must include a timezone offset"})
    if start_at and end_at and start_at > end_at:
        raise HTTPException(status_code=422, detail={"code": "invalid_date_range", "message": "start_at must be at or before end_at"})


def _aware(value: datetime | None) -> datetime | None:
    if value is not None and (value.tzinfo is None or value.utcoffset() is None):
        return value.replace(tzinfo=timezone.utc)
    return value


def _event_read(event: UsageEvent) -> UsageEventRead:
    return UsageEventRead(id=event.id, event_id=event_public_id(event), provider=event.provider.name, model=event.model.model_name, agent=event.agent.name if event.agent else None, project_id=event.project_id, session_id=event.session_id, input_tokens=event.input_tokens, output_tokens=event.output_tokens, cached_tokens=event.cached_tokens, reasoning_tokens=event.reasoning_tokens, total_tokens=event.total_tokens, inference_duration_ms=event.inference_duration_ms, started_at=_aware(event.started_at), completed_at=_aware(event.completed_at), tracking_source=event.tracking_source, accuracy_status=event.accuracy_status, metadata=event.event_metadata or {}, created_at=_aware(event.created_at))


def _event_query():
    return select(UsageEvent).options(joinedload(UsageEvent.provider), joinedload(UsageEvent.model), joinedload(UsageEvent.agent))


def _find_event(db: DbSession, identifier: str) -> UsageEvent | None:
    query = _event_query()
    if identifier.isdecimal():
        query = query.where((UsageEvent.id == int(identifier)) | (UsageEvent.external_event_id == identifier))
    else:
        query = query.where(UsageEvent.external_event_id == identifier)
    return db.scalar(query)


@app.post("/api/usage/events", response_model=UsageEventRead, status_code=status.HTTP_201_CREATED, tags=["usage"])
def create_usage_event(payload: UsageEventCreate, db: DbSession = Depends(get_session)):
    try:
        event, created = ingest_event(db, payload)
    except LookupError as exc:
        raise HTTPException(status_code=422, detail={"code": "invalid_reference", "message": str(exc)}) from exc
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status_code=422, detail={"code": "invalid_reference", "message": "A referenced project or session does not exist"}) from exc
    except Exception as exc:
        db.rollback()
        raise HTTPException(status_code=500, detail={"code": "ingestion_failed", "message": "The event could not be stored"}) from exc
    if not created:
        raise HTTPException(status_code=409, detail={"code": "duplicate_event", "message": "This usage event was already recorded", "event_id": event_public_id(event)})
    return _event_read(event)


@app.get("/api/usage/events", response_model=UsageEventPage, tags=["usage"])
def list_usage_events(provider: str | None = None, model: str | None = None, project_id: int | None = Query(default=None, gt=0), session_id: int | None = Query(default=None, gt=0), start_at: datetime | None = None, end_at: datetime | None = None, order: str = Query(default="desc", pattern="^(asc|desc)$"), limit: int = Query(default=50, ge=1, le=200), offset: int = Query(default=0, ge=0), db: DbSession = Depends(get_session)):
    _validate_range(start_at, end_at)
    filters = []
    if provider:
        filters.append(UsageEvent.provider.has(name=provider))
    if model:
        filters.append(UsageEvent.model.has(model_name=model))
    if project_id is not None:
        filters.append(UsageEvent.project_id == project_id)
    if session_id is not None:
        filters.append(UsageEvent.session_id == session_id)
    if start_at:
        filters.append(UsageEvent.started_at >= start_at.astimezone(timezone.utc))
    if end_at:
        filters.append(UsageEvent.started_at <= end_at.astimezone(timezone.utc))
    total = db.scalar(select(func.count(UsageEvent.id)).where(*filters)) or 0
    query = _event_query().where(*filters).order_by(UsageEvent.started_at.asc() if order == "asc" else UsageEvent.started_at.desc()).limit(limit).offset(offset)
    items = [_event_read(event) for event in db.scalars(query).all()]
    return UsageEventPage(items=items, total=total, limit=limit, offset=offset)


@app.get("/api/usage/events/{event_id}", response_model=UsageEventRead, tags=["usage"])
def get_usage_event(event_id: str, db: DbSession = Depends(get_session)):
    event = _find_event(db, event_id)
    if event is None:
        raise HTTPException(status_code=404, detail={"code": "event_not_found", "message": "Usage event was not found"})
    return _event_read(event)


@app.delete("/api/usage/events/{event_id}", response_model=DeleteResult, tags=["usage"])
def delete_usage_event(event_id: str, db: DbSession = Depends(get_session)):
    event = _find_event(db, event_id)
    if event is None:
        raise HTTPException(status_code=404, detail={"code": "event_not_found", "message": "Usage event was not found"})
    public_id = event_public_id(event)
    db.delete(event)
    db.commit()
    return DeleteResult(deleted=True, event_id=public_id)


def _cost_rate_read(rate: CostRate) -> dict:
    return {"id": rate.id, "provider": rate.provider.name, "model": rate.model.model_name if rate.model else None, "input_price_per_million": rate.input_price_per_million, "output_price_per_million": rate.output_price_per_million, "cached_input_price_per_million": rate.cached_input_price_per_million, "currency": rate.currency, "effective_from": _aware(rate.effective_from), "effective_until": _aware(rate.effective_until)}


@app.post("/api/cost-rates", status_code=status.HTTP_201_CREATED, tags=["costs"])
def create_cost_rate(payload: CostRateCreate, db: DbSession = Depends(get_session)):
    provider = db.scalar(select(Provider).where(Provider.name == payload.provider))
    if provider is None:
        provider = Provider(name=payload.provider, provider_type="unknown")
        db.add(provider)
        db.flush()
    model = None
    if payload.model:
        model = db.scalar(select(Model).where(Model.provider_id == provider.id, Model.model_identifier == payload.model))
        if model is None:
            model = Model(provider_id=provider.id, model_name=payload.model, model_identifier=payload.model)
            db.add(model)
            db.flush()
    rate = CostRate(provider_id=provider.id, model_id=model.id if model else None, input_price_per_million=payload.input_price_per_million, output_price_per_million=payload.output_price_per_million, cached_input_price_per_million=payload.cached_input_price_per_million, currency=payload.currency, effective_from=payload.effective_from.astimezone(timezone.utc), effective_until=payload.effective_until.astimezone(timezone.utc) if payload.effective_until else None)
    db.add(rate)
    db.commit()
    db.refresh(rate)
    return _cost_rate_read(rate)


@app.get("/api/cost-rates", tags=["costs"])
def list_cost_rates(db: DbSession = Depends(get_session)):
    rates = db.scalars(select(CostRate).options(joinedload(CostRate.provider), joinedload(CostRate.model)).order_by(CostRate.effective_from.desc())).all()
    return [_cost_rate_read(rate) for rate in rates]


@app.get("/api/costs/events/{event_id}", tags=["costs"])
def usage_event_cost(event_id: str, db: DbSession = Depends(get_session)):
    event = _find_event(db, event_id)
    if event is None:
        raise HTTPException(status_code=404, detail={"code": "event_not_found", "message": "Usage event was not found"})
    estimate = estimate_event_cost(event, rate_for_event(db, event))
    return {"event_id": event_public_id(event), **estimate}


def _analytics_dates(start_at: datetime | None, end_at: datetime | None):
    _validate_range(start_at, end_at)
    return start_at, end_at


@app.get("/api/analytics/overview", tags=["analytics"])
def analytics_overview(start_at: datetime | None = None, end_at: datetime | None = None, db: DbSession = Depends(get_session)):
    return analytics.overview(db, *_analytics_dates(start_at, end_at))


@app.get("/api/analytics/providers", tags=["analytics"])
def analytics_providers(start_at: datetime | None = None, end_at: datetime | None = None, db: DbSession = Depends(get_session)):
    return analytics.providers(db, *_analytics_dates(start_at, end_at))


@app.get("/api/analytics/models", tags=["analytics"])
def analytics_models(start_at: datetime | None = None, end_at: datetime | None = None, db: DbSession = Depends(get_session)):
    return analytics.models(db, *_analytics_dates(start_at, end_at))


@app.get("/api/analytics/daily", tags=["analytics"])
def analytics_daily(start_at: datetime | None = None, end_at: datetime | None = None, db: DbSession = Depends(get_session)):
    return analytics.time_buckets(db, "daily", *_analytics_dates(start_at, end_at))


@app.get("/api/analytics/weekly", tags=["analytics"])
def analytics_weekly(start_at: datetime | None = None, end_at: datetime | None = None, db: DbSession = Depends(get_session)):
    return analytics.time_buckets(db, "weekly", *_analytics_dates(start_at, end_at))


@app.get("/api/analytics/monthly", tags=["analytics"])
def analytics_monthly(start_at: datetime | None = None, end_at: datetime | None = None, db: DbSession = Depends(get_session)):
    return analytics.time_buckets(db, "monthly", *_analytics_dates(start_at, end_at))


@app.get("/api/analytics/projects", tags=["analytics"])
def analytics_projects(start_at: datetime | None = None, end_at: datetime | None = None, db: DbSession = Depends(get_session)):
    return analytics.projects(db, *_analytics_dates(start_at, end_at))


@app.get("/api/analytics/costs", tags=["analytics", "costs"])
def analytics_costs(start_at: datetime | None = None, end_at: datetime | None = None, db: DbSession = Depends(get_session)):
    return analytics.costs(db, *_analytics_dates(start_at, end_at))


@app.get("/api/analytics/unified", tags=["analytics"])
def analytics_unified(start_at: datetime | None = None, end_at: datetime | None = None, db: DbSession = Depends(get_session)):
    return analytics.unified_summary(db, *_analytics_dates(start_at, end_at))
