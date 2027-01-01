"""FastAPI router for Phase 6 universal capture, batch ingestion, imports, and integration registry."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session as DbSession

from tokentrack.capture_registry import list_universal_integrations
from tokentrack.database import get_session
from tokentrack.imports.service import commit_import, list_import_history, preview_import
from tokentrack.schemas import UsageEventCreate
from tokentrack.services import event_public_id, ingest_event

router = APIRouter(tags=["capture"])


class BatchUsageRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    events: list[UsageEventCreate] = Field(min_length=1, max_length=500)


class ImportPayloadRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    format: Literal["json", "jsonl", "csv"]
    content: str = Field(max_length=2_000_000)
    source_name: str | None = Field(default=None, max_length=240)


@router.post("/api/usage/events/batch")
def batch_ingest_events(body: BatchUsageRequest, db: DbSession = Depends(get_session)):
    inserted = 0
    duplicates = 0
    errors: list[dict] = []
    event_ids: list[str] = []

    for idx, payload in enumerate(body.events):
        try:
            event, created = ingest_event(db, payload)
            event_ids.append(event_public_id(event))
            if created:
                inserted += 1
            else:
                duplicates += 1
        except LookupError as exc:
            errors.append({"index": idx, "reason": str(exc)})
        except Exception as exc:
            db.rollback()
            errors.append({"index": idx, "reason": str(exc)})

    return {
        "inserted": inserted,
        "duplicates": duplicates,
        "errors": errors,
        "event_ids": event_ids,
    }


@router.get("/api/integrations")
def get_integrations(db: DbSession = Depends(get_session)):
    return list_universal_integrations(db)


@router.post("/api/imports/preview")
def preview_usage_import(body: ImportPayloadRequest, db: DbSession = Depends(get_session)):
    res = preview_import(db, fmt=body.format, content=body.content, source_name=body.source_name)
    return {
        "format": res.format,
        "total_rows": res.total_rows,
        "valid_count": res.valid_count,
        "invalid_count": res.invalid_count,
        "duplicate_count": res.duplicate_count,
        "invalid_rows": [{"row": r.row, "reason": r.reason} for r in res.invalid_rows],
        "sample_events": res.sample_events,
    }


@router.post("/api/imports/commit")
def commit_usage_import(body: ImportPayloadRequest, db: DbSession = Depends(get_session)):
    if not body.content.strip():
        raise HTTPException(status_code=422, detail={"code": "empty_import", "message": "Import content must not be empty"})
    return commit_import(db, fmt=body.format, content=body.content, source_name=body.source_name)


@router.get("/api/imports/history")
def get_import_history(db: DbSession = Depends(get_session)):
    return list_import_history(db)
