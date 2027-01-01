"""FastAPI router for multi-provider cloud AI integrations."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

from tokentrack.database import get_session
from tokentrack.integrations.anthropic.adapter import AnthropicAdapter
from tokentrack.integrations.base import ProviderClientError
from tokentrack.integrations.collector import UnifiedUsageCollector, _upsert_state, sync_provider_models
from tokentrack.integrations.credentials import CredentialManager
from tokentrack.integrations.gemini.adapter import GeminiAdapter
from tokentrack.integrations.openai.adapter import OpenAIAdapter
from tokentrack.integrations.registry import ProviderRegistry
from tokentrack.models import IntegrationState, Model, Provider, UsageEvent

router = APIRouter(prefix="/api/providers", tags=["providers"])

_default_registry = ProviderRegistry()
_default_registry.register(OpenAIAdapter())
_default_registry.register(AnthropicAdapter())
_default_registry.register(GeminiAdapter())

_default_credentials = CredentialManager()


def get_provider_registry() -> ProviderRegistry:
    return _default_registry


def get_credential_manager() -> CredentialManager:
    return _default_credentials


def _aware(value: datetime | None) -> datetime | None:
    if value is not None and (value.tzinfo is None or value.utcoffset() is None):
        return value.replace(tzinfo=timezone.utc)
    return value


class ProviderConfigureRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    api_key: str | None = Field(default=None, max_length=512)
    base_url: str | None = Field(default=None, max_length=240)
    clear: bool = False


class ProviderTestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    api_key: str | None = Field(default=None, max_length=512)
    base_url: str | None = Field(default=None, max_length=240)


class ProviderInvokeRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    model: str = Field(min_length=1, max_length=180)
    payload: dict[str, Any] = Field(default_factory=dict)
    endpoint_type: str | None = None
    stream: bool = False
    request_id: str | None = Field(default=None, min_length=1, max_length=240)
    project_id: int | None = Field(default=None, gt=0)
    session_id: int | None = Field(default=None, gt=0)
    agent: str | None = Field(default=None, min_length=1, max_length=120)


def _provider_summary(
    db: DbSession,
    adapter_id: str,
    registry: ProviderRegistry,
    credentials: CredentialManager,
) -> dict[str, Any]:
    adapter = registry.get(adapter_id)
    cred = credentials.get_status(adapter.provider_id)
    state = db.scalar(select(IntegrationState).where(IntegrationState.provider_name == adapter.display_name))
    provider_row = db.scalar(select(Provider).where(Provider.name == adapter.display_name))

    model_count = 0
    request_count = 0
    total_tokens = 0
    last_collected_at: datetime | None = None

    if provider_row is not None:
        model_count = int(
            db.scalar(
                select(func.count(Model.id)).where(Model.provider_id == provider_row.id, Model.is_installed.is_(True))
            )
            or 0
        )
        stats = db.execute(
            select(
                func.count(UsageEvent.id),
                func.coalesce(func.sum(UsageEvent.total_tokens), 0),
                func.max(UsageEvent.started_at),
            ).where(UsageEvent.provider_id == provider_row.id)
        ).one()
        request_count = int(stats[0] or 0)
        total_tokens = int(stats[1] or 0)
        last_collected_at = _aware(stats[2])

    status = state.status if state else ("disconnected" if not cred.configured else "configured")
    return {
        "provider_id": adapter.provider_id,
        "display_name": adapter.display_name,
        "provider_type": "cloud",
        "endpoint": cred.base_url or (state.endpoint if state else adapter.default_endpoint),
        "status": status,
        "configured": cred.configured,
        "masked_key": cred.masked_key,
        "credential_source": cred.source,
        "model_count": model_count,
        "request_count": request_count,
        "total_tokens": total_tokens,
        "last_checked_at": _aware(state.last_checked_at) if state else None,
        "last_synced_at": _aware(state.last_synced_at) if state else None,
        "last_collected_at": last_collected_at,
        "last_error": state.last_error if state else None,
        "observation_note": (
            f"Records usage from requests routed through TokenTrack's {adapter.display_name} adapter "
            "or explicitly ingested via /api/usage/events. Consumer subscriptions (e.g. ChatGPT Plus/Pro) "
            "and external apps are not automatically observed."
        ),
    }


def _get_adapter_or_404(registry: ProviderRegistry, provider_id: str):
    try:
        return registry.get(provider_id)
    except KeyError as exc:
        raise HTTPException(
            status_code=404,
            detail={"code": "unknown_provider", "message": f"Provider '{provider_id}' is not supported"},
        ) from exc


@router.get("")
def list_providers(
    db: DbSession = Depends(get_session),
    registry: ProviderRegistry = Depends(get_provider_registry),
    credentials: CredentialManager = Depends(get_credential_manager),
):
    return [_provider_summary(db, adapter.provider_id, registry, credentials) for adapter in registry.all()]


@router.post("/{provider_id}/configure")
def configure_provider(
    provider_id: str,
    body: ProviderConfigureRequest,
    db: DbSession = Depends(get_session),
    registry: ProviderRegistry = Depends(get_provider_registry),
    credentials: CredentialManager = Depends(get_credential_manager),
):
    adapter = _get_adapter_or_404(registry, provider_id)
    if body.clear:
        credentials.clear_credential(adapter.provider_id)
        _upsert_state(
            db,
            provider_name=adapter.display_name,
            endpoint=adapter.default_endpoint,
            status="disconnected",
            error="",
        )
        return _provider_summary(db, adapter.provider_id, registry, credentials)

    if not body.api_key or not body.api_key.strip():
        raise HTTPException(
            status_code=422,
            detail={"code": "invalid_credential", "message": "api_key must not be blank unless clear=true"},
        )
    credentials.set_credential(adapter.provider_id, body.api_key, base_url=body.base_url)
    return _provider_summary(db, adapter.provider_id, registry, credentials)


@router.post("/{provider_id}/test")
def test_provider_connection(
    provider_id: str,
    body: ProviderTestRequest | None = None,
    db: DbSession = Depends(get_session),
    registry: ProviderRegistry = Depends(get_provider_registry),
    credentials: CredentialManager = Depends(get_credential_manager),
):
    adapter = _get_adapter_or_404(registry, provider_id)
    stored_key, _, stored_base = credentials.get_secret(adapter.provider_id)
    key_to_use = body.api_key.strip() if body and body.api_key and body.api_key.strip() else stored_key
    base_to_use = body.base_url.strip() if body and body.base_url and body.base_url.strip() else stored_base

    result = adapter.test_connection(key_to_use, base_url=base_to_use)
    _upsert_state(
        db,
        provider_name=adapter.display_name,
        endpoint=result.endpoint,
        status=result.status,
        installed_model_count=result.model_count,
        checked_at=result.checked_at,
        error=result.error or "",
    )
    return {
        "provider": result.provider,
        "provider_id": adapter.provider_id,
        "status": result.status,
        "reachable": result.reachable,
        "endpoint": result.endpoint,
        "model_count": result.model_count,
        "latency_ms": result.latency_ms,
        "checked_at": _aware(result.checked_at),
        "error": result.error,
    }


@router.get("/{provider_id}/models")
def list_provider_models(
    provider_id: str,
    sync: bool = False,
    db: DbSession = Depends(get_session),
    registry: ProviderRegistry = Depends(get_provider_registry),
    credentials: CredentialManager = Depends(get_credential_manager),
):
    adapter = _get_adapter_or_404(registry, provider_id)
    if sync:
        _, err = sync_provider_models(db, adapter, credentials)
        if err:
            raise HTTPException(status_code=502, detail={"code": "sync_failed", "message": err})
    provider_row = db.scalar(select(Provider).where(Provider.name == adapter.display_name))
    if provider_row is None:
        return []
    rows = db.scalars(
        select(Model)
        .where(Model.provider_id == provider_row.id)
        .order_by(Model.is_installed.desc(), Model.model_name.asc())
    ).all()
    return [
        {
            "id": m.id,
            "model_name": m.model_name,
            "model_identifier": m.model_identifier,
            "family": m.family,
            "is_installed": m.is_installed,
            "last_seen_at": _aware(m.last_seen_at),
        }
        for m in rows
    ]


@router.post("/{provider_id}/sync")
def sync_provider(
    provider_id: str,
    db: DbSession = Depends(get_session),
    registry: ProviderRegistry = Depends(get_provider_registry),
    credentials: CredentialManager = Depends(get_credential_manager),
):
    adapter = _get_adapter_or_404(registry, provider_id)
    discovered, err = sync_provider_models(db, adapter, credentials)
    return {
        "provider_id": adapter.provider_id,
        "display_name": adapter.display_name,
        "models_discovered": len(discovered),
        "error": err,
    }


@router.post("/{provider_id}/invoke")
def invoke_provider(
    provider_id: str,
    body: ProviderInvokeRequest,
    db: DbSession = Depends(get_session),
    registry: ProviderRegistry = Depends(get_provider_registry),
    credentials: CredentialManager = Depends(get_credential_manager),
):
    adapter = _get_adapter_or_404(registry, provider_id)
    collector = UnifiedUsageCollector(credentials)
    if body.stream:
        stream_iter = collector.run_stream(
            db,
            adapter,
            model=body.model,
            payload=body.payload,
            endpoint_type=body.endpoint_type,
            request_id=body.request_id,
            project_id=body.project_id,
            session_id=body.session_id,
            agent=body.agent,
        )
        return StreamingResponse(stream_iter, media_type="text/event-stream")

    try:
        response_data, telemetry, created = collector.run_sync(
            db,
            adapter,
            model=body.model,
            payload=body.payload,
            endpoint_type=body.endpoint_type,
            request_id=body.request_id,
            project_id=body.project_id,
            session_id=body.session_id,
            agent=body.agent,
        )
        return {
            "provider": telemetry.provider,
            "model": telemetry.model,
            "recorded": created,
            "telemetry": {
                "input_tokens": telemetry.input_tokens,
                "output_tokens": telemetry.output_tokens,
                "cached_tokens": telemetry.cached_tokens,
                "reasoning_tokens": telemetry.reasoning_tokens,
                "total_tokens": telemetry.total_tokens,
                "inference_duration_ms": telemetry.inference_duration_ms,
                "partial_telemetry": telemetry.partial_telemetry,
            },
            "response": response_data,
        }
    except ProviderClientError as exc:
        raise HTTPException(
            status_code=exc.status_code or 502,
            detail={"code": exc.code, "message": str(exc)},
        ) from exc
