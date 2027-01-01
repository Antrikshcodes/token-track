"""FastAPI router for TokenTrack's local Ollama integration."""
from __future__ import annotations

from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import and_, case, func, select
from sqlalchemy.orm import Session as DbSession, joinedload

from tokentrack.config import settings
from tokentrack.database import get_session
from tokentrack.models import IntegrationState, Model, Provider, UsageEvent
from tokentrack.ollama.client import OllamaClient, OllamaClientError
from tokentrack.ollama.collector import OllamaUsageCollector
from tokentrack.ollama.discovery import sync_ollama_models
from tokentrack.ollama.interfaces import OllamaEndpointConfig
from tokentrack.ollama.monitor import OLLAMA_PROVIDER_NAME, OllamaConnectionMonitor
from tokentrack.ollama.schemas import (
    OllamaActivityItem,
    OllamaActivityResponse,
    OllamaModelRead,
    OllamaModelUsageRead,
    OllamaProxyRequest,
    OllamaStatusResponse,
    OllamaSyncResponse,
    OllamaTestRequest,
    OllamaUsageOverview,
    OllamaUsageResponse,
)
from tokentrack.services import event_public_id

router = APIRouter(prefix="/api/ollama", tags=["ollama"])


def _on_monitor_recover(db: DbSession, client: OllamaClient) -> None:
    sync_ollama_models(db, client)


ollama_monitor = OllamaConnectionMonitor(on_recover=_on_monitor_recover)


def get_ollama_monitor() -> OllamaConnectionMonitor:
    return ollama_monitor


def _aware(value: datetime | None) -> datetime | None:
    if value is not None and (value.tzinfo is None or value.utcoffset() is None):
        return value.replace(tzinfo=timezone.utc)
    return value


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


def _installed_count(db: DbSession) -> int:
    provider = db.scalar(select(Provider).where(Provider.name == OLLAMA_PROVIDER_NAME))
    if provider is None:
        return 0
    return int(
        db.scalar(
            select(func.count(Model.id)).where(Model.provider_id == provider.id, Model.is_installed.is_(True))
        )
        or 0
    )


@router.get("/status", response_model=OllamaStatusResponse)
def ollama_status(
    refresh: bool = False,
    db: DbSession = Depends(get_session),
    monitor: OllamaConnectionMonitor = Depends(get_ollama_monitor),
):
    health, recovered = monitor.check_health(force=refresh, db=db)
    if recovered:
        sync_ollama_models(db, monitor.client, monitor=monitor)
    state = db.scalar(select(IntegrationState).where(IntegrationState.provider_name == OLLAMA_PROVIDER_NAME))
    installed_count = _installed_count(db)
    return OllamaStatusResponse(
        status=health.status,
        endpoint=health.endpoint,
        reachable=health.reachable,
        version=health.version or (state.version if state else None),
        installed_model_count=installed_count,
        last_checked_at=_aware(health.checked_at),
        last_synced_at=_aware(state.last_synced_at) if state else None,
        last_error=health.error,
    )


@router.post("/test", response_model=OllamaStatusResponse)
def ollama_test_connection(
    payload: OllamaTestRequest | None = None,
    db: DbSession = Depends(get_session),
    monitor: OllamaConnectionMonitor = Depends(get_ollama_monitor),
):
    if payload and (payload.host or payload.port or payload.base_url or payload.timeout_seconds):
        config = OllamaEndpointConfig(
            host=payload.host or settings.ollama_host,
            port=payload.port or settings.ollama_port,
            base_url=payload.base_url,
            timeout_seconds=payload.timeout_seconds or settings.ollama_timeout_seconds,
            generate_timeout_seconds=settings.ollama_generate_timeout_seconds,
        )
        if payload.apply:
            monitor.configure_endpoint(config)
            health, _ = monitor.check_health(force=True, db=db)
        else:
            temp_client = OllamaClient(config, transport=monitor.client._transport)
            health = temp_client.check_health()
    else:
        health, _ = monitor.check_health(force=True, db=db)

    state = db.scalar(select(IntegrationState).where(IntegrationState.provider_name == OLLAMA_PROVIDER_NAME))
    return OllamaStatusResponse(
        status=health.status,
        endpoint=health.endpoint,
        reachable=health.reachable,
        version=health.version or (state.version if state else None),
        installed_model_count=_installed_count(db),
        last_checked_at=_aware(health.checked_at),
        last_synced_at=_aware(state.last_synced_at) if state else None,
        last_error=health.error,
    )


@router.get("/models", response_model=list[OllamaModelRead])
def ollama_models(
    include_removed: bool = True,
    sync: bool = False,
    db: DbSession = Depends(get_session),
    monitor: OllamaConnectionMonitor = Depends(get_ollama_monitor),
):
    if sync:
        sync_ollama_models(db, monitor.client, monitor=monitor)
    provider = db.scalar(select(Provider).where(Provider.name == OLLAMA_PROVIDER_NAME))
    if provider is None:
        return []
    query = select(Model).where(Model.provider_id == provider.id)
    if not include_removed:
        query = query.where(Model.is_installed.is_(True))
    query = query.order_by(Model.is_installed.desc(), Model.model_name.asc())
    rows = db.scalars(query).all()
    return [
        OllamaModelRead(
            id=item.id,
            model_name=item.model_name,
            model_identifier=item.model_identifier,
            family=item.family,
            parameter_size=item.parameter_size,
            quantization_level=item.quantization_level,
            model_format=item.model_format,
            size_bytes=item.size_bytes,
            digest=item.digest,
            modified_at=_aware(item.modified_at),
            is_installed=item.is_installed,
            last_seen_at=_aware(item.last_seen_at),
        )
        for item in rows
    ]


@router.post("/sync", response_model=OllamaSyncResponse)
def ollama_sync(
    db: DbSession = Depends(get_session),
    monitor: OllamaConnectionMonitor = Depends(get_ollama_monitor),
):
    result = sync_ollama_models(db, monitor.client, monitor=monitor)
    return OllamaSyncResponse(
        status=result.status,
        endpoint=result.endpoint,
        synced_at=_aware(result.synced_at),
        models_discovered=result.models_discovered,
        models_added=result.models_added,
        models_updated=result.models_updated,
        models_removed=result.models_removed,
        error=result.error,
    )


@router.get("/usage", response_model=OllamaUsageResponse)
def ollama_usage(
    start_at: datetime | None = None,
    end_at: datetime | None = None,
    db: DbSession = Depends(get_session),
):
    _validate_range(start_at, end_at)
    provider = db.scalar(select(Provider).where(Provider.name == OLLAMA_PROVIDER_NAME))
    if provider is None:
        return OllamaUsageResponse(
            overview=OllamaUsageOverview(
                total_input_tokens=0,
                total_output_tokens=0,
                total_tokens=0,
                total_requests=0,
                average_inference_duration_ms=None,
                verified_requests=0,
                partial_or_unavailable_requests=0,
            ),
            models=[],
        )

    event_filters = [UsageEvent.provider_id == provider.id]
    if start_at is not None:
        event_filters.append(UsageEvent.started_at >= start_at.astimezone(timezone.utc))
    if end_at is not None:
        event_filters.append(UsageEvent.started_at <= end_at.astimezone(timezone.utc))

    total_expr = func.coalesce(
        UsageEvent.total_tokens,
        case(
            (and_(UsageEvent.input_tokens.is_not(None), UsageEvent.output_tokens.is_not(None)), UsageEvent.input_tokens + UsageEvent.output_tokens),
            else_=None,
        ),
    )

    overview_row = db.execute(
        select(
            func.coalesce(func.sum(UsageEvent.input_tokens), 0),
            func.coalesce(func.sum(UsageEvent.output_tokens), 0),
            func.coalesce(func.sum(total_expr), 0),
            func.count(UsageEvent.id),
            func.avg(UsageEvent.inference_duration_ms),
            func.coalesce(func.sum(case((UsageEvent.accuracy_status == "verified", 1), else_=0)), 0),
            func.coalesce(func.sum(case((UsageEvent.accuracy_status != "verified", 1), else_=0)), 0),
        ).where(*event_filters)
    ).one()

    join_conditions = [UsageEvent.model_id == Model.id, UsageEvent.provider_id == provider.id]
    if start_at is not None:
        join_conditions.append(UsageEvent.started_at >= start_at.astimezone(timezone.utc))
    if end_at is not None:
        join_conditions.append(UsageEvent.started_at <= end_at.astimezone(timezone.utc))

    model_rows = db.execute(
        select(
            Model.id,
            Model.model_name,
            Model.model_identifier,
            Model.family,
            Model.parameter_size,
            Model.quantization_level,
            Model.is_installed,
            func.coalesce(func.sum(UsageEvent.input_tokens), 0),
            func.coalesce(func.sum(UsageEvent.output_tokens), 0),
            func.coalesce(func.sum(total_expr), 0),
            func.count(UsageEvent.id),
            func.avg(UsageEvent.inference_duration_ms),
            func.coalesce(func.sum(case((total_expr.is_(None), 1), else_=0)), 0),
        )
        .outerjoin(UsageEvent, and_(*join_conditions))
        .where(Model.provider_id == provider.id)
        .group_by(Model.id)
        .order_by(func.coalesce(func.sum(total_expr), 0).desc(), Model.is_installed.desc(), Model.model_name.asc())
    ).all()

    return OllamaUsageResponse(
        overview=OllamaUsageOverview(
            total_input_tokens=int(overview_row[0] or 0),
            total_output_tokens=int(overview_row[1] or 0),
            total_tokens=int(overview_row[2] or 0),
            total_requests=int(overview_row[3] or 0),
            average_inference_duration_ms=float(overview_row[4]) if overview_row[4] is not None else None,
            verified_requests=int(overview_row[5] or 0),
            partial_or_unavailable_requests=int(overview_row[6] or 0),
        ),
        models=[
            OllamaModelUsageRead(
                model_id=row[0],
                model_name=row[1],
                model_identifier=row[2],
                family=row[3],
                parameter_size=row[4],
                quantization_level=row[5],
                is_installed=bool(row[6]),
                input_tokens=int(row[7] or 0),
                output_tokens=int(row[8] or 0),
                total_tokens=int(row[9] or 0),
                request_count=int(row[10] or 0),
                average_inference_duration_ms=float(row[11]) if row[11] is not None else None,
                unknown_token_events=int(row[12] or 0),
            )
            for row in model_rows
        ],
    )


@router.get("/activity", response_model=OllamaActivityResponse)
def ollama_activity(
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: DbSession = Depends(get_session),
):
    provider = db.scalar(select(Provider).where(Provider.name == OLLAMA_PROVIDER_NAME))
    if provider is None:
        return OllamaActivityResponse(items=[], total=0, limit=limit, offset=offset)

    total = int(db.scalar(select(func.count(UsageEvent.id)).where(UsageEvent.provider_id == provider.id)) or 0)
    events = (
        db.scalars(
            select(UsageEvent)
            .options(joinedload(UsageEvent.model))
            .where(UsageEvent.provider_id == provider.id)
            .order_by(UsageEvent.started_at.desc(), UsageEvent.id.desc())
            .limit(limit)
            .offset(offset)
        )
        .all()
    )
    items = []
    for event in events:
        meta = event.event_metadata or {}
        items.append(
            OllamaActivityItem(
                id=event.id,
                event_id=event_public_id(event),
                model=event.model.model_name,
                input_tokens=event.input_tokens,
                output_tokens=event.output_tokens,
                total_tokens=event.total_tokens,
                inference_duration_ms=event.inference_duration_ms,
                started_at=_aware(event.started_at),
                completed_at=_aware(event.completed_at),
                tracking_source=event.tracking_source,
                accuracy_status=event.accuracy_status,
                partial_telemetry=bool(meta.get("partial_telemetry", False)),
                stream=bool(meta.get("stream", False)),
                endpoint=meta.get("endpoint") if isinstance(meta.get("endpoint"), str) else None,
                error=meta.get("error") if isinstance(meta.get("error"), str) else None,
            )
        )
    return OllamaActivityResponse(items=items, total=total, limit=limit, offset=offset)


def _handle_proxy(
    endpoint_type: str,
    payload: OllamaProxyRequest,
    db: DbSession,
    monitor: OllamaConnectionMonitor,
):
    collector = OllamaUsageCollector(monitor.client)
    ollama_body = payload.to_ollama_payload()
    if payload.stream:
        stream_iter = collector.run_stream(
            db,
            endpoint_type=endpoint_type,  # type: ignore[arg-type]
            payload=ollama_body,
            request_id=payload.request_id,
            project_id=payload.project_id,
            session_id=payload.session_id,
            agent=payload.agent,
        )
        return StreamingResponse(stream_iter, media_type="application/x-ndjson")

    try:
        response_data, _, _ = collector.run_sync(
            db,
            endpoint_type=endpoint_type,  # type: ignore[arg-type]
            payload=ollama_body,
            request_id=payload.request_id,
            project_id=payload.project_id,
            session_id=payload.session_id,
            agent=payload.agent,
        )
        return response_data
    except OllamaClientError as exc:
        status_code = exc.status_code or (504 if exc.code == "ollama_timeout" else 503)
        raise HTTPException(status_code=status_code, detail={"code": exc.code, "message": str(exc)}) from exc


@router.post("/generate")
def ollama_generate(
    payload: OllamaProxyRequest,
    db: DbSession = Depends(get_session),
    monitor: OllamaConnectionMonitor = Depends(get_ollama_monitor),
):
    return _handle_proxy("generate", payload, db, monitor)


@router.post("/chat")
def ollama_chat(
    payload: OllamaProxyRequest,
    db: DbSession = Depends(get_session),
    monitor: OllamaConnectionMonitor = Depends(get_ollama_monitor),
):
    return _handle_proxy("chat", payload, db, monitor)
