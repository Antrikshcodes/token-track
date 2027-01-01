"""Unified usage collection and model sync for cloud providers."""
from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from tokentrack.integrations.base import NormalizedTelemetry, ProviderAdapter, ProviderClientError, ProviderModelInfo
from tokentrack.integrations.credentials import CredentialManager
from tokentrack.models import IntegrationState, Model, Provider
from tokentrack.schemas import UsageEventCreate
from tokentrack.services import ingest_event


def map_normalized_telemetry_to_event(
    telemetry: NormalizedTelemetry,
    *,
    project_id: int | None = None,
    session_id: int | None = None,
    agent: str | None = None,
) -> UsageEventCreate:
    """Map NormalizedTelemetry from any cloud provider into UsageEventCreate."""
    has_verified = (
        not telemetry.interrupted
        and telemetry.input_tokens is not None
        and telemetry.output_tokens is not None
    )
    accuracy_status = "verified" if has_verified else "unavailable"

    metadata: dict[str, Any] = {
        "collection_mode": "instrumented_cloud_request",
        "endpoint": telemetry.endpoint,
        "stream": telemetry.stream,
        "partial_telemetry": telemetry.partial_telemetry,
        "interrupted": telemetry.interrupted,
        **telemetry.provider_metadata,
    }
    if telemetry.error:
        metadata["error"] = telemetry.error

    return UsageEventCreate(
        event_id=telemetry.request_id,
        provider=telemetry.provider,
        model=telemetry.model,
        agent=agent,
        project_id=project_id,
        session_id=session_id,
        input_tokens=telemetry.input_tokens,
        output_tokens=telemetry.output_tokens,
        cached_tokens=telemetry.cached_tokens,
        reasoning_tokens=telemetry.reasoning_tokens,
        total_tokens=telemetry.total_tokens,
        inference_duration_ms=telemetry.inference_duration_ms,
        started_at=telemetry.started_at,
        completed_at=telemetry.completed_at,
        tracking_source=telemetry.tracking_source,
        accuracy_status=accuracy_status,
        metadata=metadata,
    )


def sync_provider_models(
    db: Session,
    adapter: ProviderAdapter,
    credentials: CredentialManager,
) -> tuple[list[ProviderModelInfo], str | None]:
    """Discover and upsert models for a cloud provider without duplicating rows."""
    api_key, _, base_url = credentials.get_secret(adapter.provider_id)
    now = datetime.now(timezone.utc)
    endpoint = (base_url or adapter.default_endpoint).rstrip("/")

    try:
        discovered = adapter.list_models(api_key, base_url=endpoint)
    except ProviderClientError as exc:
        _upsert_state(
            db,
            provider_name=adapter.display_name,
            endpoint=endpoint,
            status="disconnected" if not api_key else "error",
            checked_at=now,
            error=str(exc),
        )
        return [], str(exc)

    provider = db.scalar(select(Provider).where(Provider.name == adapter.display_name))
    if provider is None:
        provider = Provider(name=adapter.display_name, provider_type="cloud", status="available")
        db.add(provider)
        db.flush()
    elif provider.provider_type != "cloud":
        provider.provider_type = "cloud"

    existing_models = db.scalars(select(Model).where(Model.provider_id == provider.id)).all()
    by_identifier = {m.model_identifier: m for m in existing_models}
    seen: set[str] = set()

    for item in discovered:
        seen.add(item.model_identifier)
        existing = by_identifier.get(item.model_identifier)
        if existing is None:
            db.add(
                Model(
                    provider_id=provider.id,
                    model_name=item.name,
                    model_identifier=item.model_identifier,
                    model_type=item.model_type,
                    is_local=False,
                    family=item.family,
                    is_installed=True,
                    last_seen_at=now,
                )
            )
        else:
            existing.model_name = item.name
            existing.is_local = False
            existing.family = item.family or existing.family
            existing.is_installed = True
            existing.last_seen_at = now

    for existing in existing_models:
        if existing.model_identifier not in seen and existing.is_installed:
            existing.is_installed = False

    db.commit()
    _upsert_state(
        db,
        provider_name=adapter.display_name,
        endpoint=endpoint,
        status="connected",
        installed_model_count=len(discovered),
        checked_at=now,
        synced_at=now,
        error="",
    )
    return discovered, None


def _upsert_state(
    db: Session,
    *,
    provider_name: str,
    endpoint: str,
    status: str,
    installed_model_count: int | None = None,
    checked_at: datetime | None = None,
    synced_at: datetime | None = None,
    error: str | None = None,
) -> IntegrationState:
    state = db.scalar(select(IntegrationState).where(IntegrationState.provider_name == provider_name))
    if state is None:
        state = IntegrationState(provider_name=provider_name, endpoint=endpoint, status=status)
        db.add(state)
    state.endpoint = endpoint
    state.status = status
    if installed_model_count is not None:
        state.installed_model_count = installed_model_count
    if checked_at is not None:
        state.last_checked_at = checked_at
    if synced_at is not None:
        state.last_synced_at = synced_at
    if error is not None:
        state.last_error = error or None
    db.commit()
    db.refresh(state)
    return state


class UnifiedUsageCollector:
    """Executes instrumented requests through any registered ProviderAdapter and ingests events."""

    def __init__(self, credentials: CredentialManager):
        self.credentials = credentials

    def run_sync(
        self,
        db: Session,
        adapter: ProviderAdapter,
        *,
        model: str,
        payload: dict[str, Any],
        endpoint_type: str | None = None,
        request_id: str | None = None,
        project_id: int | None = None,
        session_id: int | None = None,
        agent: str | None = None,
    ) -> tuple[dict[str, Any], NormalizedTelemetry, bool]:
        api_key, _, base_url = self.credentials.get_secret(adapter.provider_id)
        started_at = datetime.now(timezone.utc)
        try:
            response_data, telemetry = adapter.invoke_sync(
                api_key,
                model=model,
                payload=payload,
                endpoint_type=endpoint_type,
                base_url=base_url,
                request_id=request_id,
            )
        except ProviderClientError as exc:
            failed_tel = NormalizedTelemetry(
                provider=adapter.display_name,
                model=model,
                endpoint=endpoint_type or "default",
                stream=False,
                started_at=started_at,
                completed_at=datetime.now(timezone.utc),
                input_tokens=None,
                output_tokens=None,
                tracking_source=adapter.tracking_source,
                request_id=request_id,
                partial_telemetry=True,
                interrupted=True,
                error=str(exc),
            )
            ingest_event(db, map_normalized_telemetry_to_event(failed_tel, project_id=project_id, session_id=session_id, agent=agent))
            raise

        event_payload = map_normalized_telemetry_to_event(
            telemetry, project_id=project_id, session_id=session_id, agent=agent
        )
        _, created = ingest_event(db, event_payload)
        return response_data, telemetry, created

    def run_stream(
        self,
        db: Session,
        adapter: ProviderAdapter,
        *,
        model: str,
        payload: dict[str, Any],
        endpoint_type: str | None = None,
        request_id: str | None = None,
        project_id: int | None = None,
        session_id: int | None = None,
        agent: str | None = None,
    ) -> Iterator[str]:
        api_key, _, base_url = self.credentials.get_secret(adapter.provider_id)
        final_telemetry: NormalizedTelemetry | None = None
        started_at = datetime.now(timezone.utc)
        try:
            for chunk, telemetry in adapter.invoke_stream(
                api_key,
                model=model,
                payload=payload,
                endpoint_type=endpoint_type,
                base_url=base_url,
                request_id=request_id,
            ):
                if telemetry is not None:
                    final_telemetry = telemetry
                if chunk:
                    yield chunk
        except ProviderClientError as exc:
            if final_telemetry is None:
                final_telemetry = NormalizedTelemetry(
                    provider=adapter.display_name,
                    model=model,
                    endpoint=endpoint_type or "default",
                    stream=True,
                    started_at=started_at,
                    completed_at=datetime.now(timezone.utc),
                    input_tokens=None,
                    output_tokens=None,
                    tracking_source=adapter.tracking_source,
                    request_id=request_id,
                    partial_telemetry=True,
                    interrupted=True,
                    error=str(exc),
                )
            raise
        finally:
            if final_telemetry is not None:
                ingest_event(
                    db,
                    map_normalized_telemetry_to_event(
                        final_telemetry, project_id=project_id, session_id=session_id, agent=agent
                    ),
                )
