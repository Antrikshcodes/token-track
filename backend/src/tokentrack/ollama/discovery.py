"""Model discovery and registry synchronization for local Ollama models."""
from __future__ import annotations

from datetime import datetime, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from tokentrack.models import Model, Provider
from tokentrack.ollama.client import OllamaClient, OllamaClientError
from tokentrack.ollama.interfaces import OllamaModelInfo, OllamaSyncResult
from tokentrack.ollama.monitor import OLLAMA_PROVIDER_NAME, OllamaConnectionMonitor


def get_or_create_ollama_provider(db: Session) -> Provider:
    provider = db.scalar(select(Provider).where(Provider.name == OLLAMA_PROVIDER_NAME))
    if provider is None:
        provider = Provider(name=OLLAMA_PROVIDER_NAME, provider_type="local", status="available")
        db.add(provider)
        db.flush()
    elif provider.provider_type != "local":
        provider.provider_type = "local"
    return provider


def sync_ollama_models(
    db: Session,
    client: OllamaClient,
    *,
    monitor: OllamaConnectionMonitor | None = None,
) -> OllamaSyncResult:
    """Discover installed Ollama models and synchronize them with TokenTrack's database.

    - Upserts discovered models without creating duplicate records.
    - Marks models that are no longer installed as ``is_installed=False`` while preserving
      the model rows and all historical usage events.
    """
    synced_at = datetime.now(timezone.utc)
    try:
        discovered: list[OllamaModelInfo] = client.list_models()
    except OllamaClientError as exc:
        status = "disconnected" if exc.code == "ollama_unreachable" else "error"
        if monitor is not None:
            monitor.persist_state(db, error=str(exc))
        return OllamaSyncResult(
            status=status,
            endpoint=client.endpoint,
            synced_at=None,
            models_discovered=0,
            models_added=0,
            models_updated=0,
            models_removed=0,
            error=str(exc),
        )

    provider = get_or_create_ollama_provider(db)
    existing_models = db.scalars(select(Model).where(Model.provider_id == provider.id)).all()
    by_identifier = {model.model_identifier: model for model in existing_models}
    seen_identifiers: set[str] = set()

    added = 0
    updated = 0
    for item in discovered:
        seen_identifiers.add(item.model_identifier)
        existing = by_identifier.get(item.model_identifier)
        if existing is None:
            db.add(
                Model(
                    provider_id=provider.id,
                    model_name=item.name,
                    model_identifier=item.model_identifier,
                    model_type="llm",
                    is_local=True,
                    family=item.family,
                    parameter_size=item.parameter_size,
                    quantization_level=item.quantization_level,
                    model_format=item.model_format,
                    size_bytes=item.size_bytes,
                    digest=item.digest,
                    modified_at=item.modified_at,
                    is_installed=True,
                    last_seen_at=synced_at,
                )
            )
            added += 1
        else:
            existing.model_name = item.name
            existing.is_local = True
            existing.model_type = "llm" if existing.model_type == "unknown" else existing.model_type
            existing.family = item.family
            existing.parameter_size = item.parameter_size
            existing.quantization_level = item.quantization_level
            existing.model_format = item.model_format
            existing.size_bytes = item.size_bytes
            existing.digest = item.digest
            existing.modified_at = item.modified_at
            existing.is_installed = True
            existing.last_seen_at = synced_at
            updated += 1

    removed = 0
    for existing in existing_models:
        if existing.model_identifier not in seen_identifiers and existing.is_installed:
            existing.is_installed = False
            removed += 1

    provider.status = "available"
    db.commit()

    if monitor is not None:
        health, _ = monitor.check_health(force=True, db=db)
        monitor.persist_state(
            db,
            health=health,
            installed_model_count=len(discovered),
            synced_at=synced_at,
            error="",
        )

    return OllamaSyncResult(
        status="connected",
        endpoint=client.endpoint,
        synced_at=synced_at,
        models_discovered=len(discovered),
        models_added=added,
        models_updated=updated,
        models_removed=removed,
    )
