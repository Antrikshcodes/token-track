"""Structured JSON, JSONL, and CSV usage import parser, validator, and deduplicator."""
from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from tokentrack.models import ActivityEvent, Project, UsageEvent
from tokentrack.productivity.activity import record_activity
from tokentrack.schemas import UsageEventCreate
from tokentrack.services import _dedupe_key, ingest_event

ImportFormat = Literal["json", "jsonl", "csv"]


@dataclass(slots=True)
class ImportRowIssue:
    row: int
    reason: str


@dataclass(slots=True)
class ImportPreviewResult:
    format: ImportFormat
    total_rows: int
    valid_count: int
    invalid_count: int
    duplicate_count: int
    invalid_rows: list[ImportRowIssue] = field(default_factory=list)
    sample_events: list[dict[str, Any]] = field(default_factory=list)
    validated_events: list[UsageEventCreate] = field(default_factory=list)


def _parse_int_field(val: Any) -> int | None:
    if val is None or val == "":
        return None
    if isinstance(val, bool):
        raise ValueError("boolean is not a valid integer")
    if isinstance(val, int):
        return val
    if isinstance(val, str):
        return int(val.strip())
    raise ValueError("expected integer")


def _parse_timestamp(val: Any) -> datetime:
    if isinstance(val, datetime):
        dt = val
    elif isinstance(val, str) and val.strip():
        text = val.strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        dt = datetime.fromisoformat(text)
    else:
        raise ValueError("started_at timestamp is required")
    if dt.tzinfo is None or dt.utcoffset() is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def _parse_raw_rows(fmt: ImportFormat, content: str) -> list[tuple[int, dict[str, Any]]]:
    stripped = content.strip()
    if not stripped:
        return []
    if fmt == "json":
        parsed = json.loads(stripped)
        if isinstance(parsed, dict) and isinstance(parsed.get("events"), list):
            parsed = parsed["events"]
        if not isinstance(parsed, list):
            raise ValueError("JSON import must be an array of event objects or {\"events\": [...]}")
        rows: list[tuple[int, dict[str, Any]]] = []
        for idx, item in enumerate(parsed, start=1):
            if not isinstance(item, dict):
                raise ValueError(f"Row {idx} must be a JSON object")
            rows.append((idx, item))
        return rows

    if fmt == "jsonl":
        rows = []
        for idx, line in enumerate(stripped.splitlines(), start=1):
            clean = line.strip()
            if not clean:
                continue
            item = json.loads(clean)
            if not isinstance(item, dict):
                raise ValueError(f"Line {idx} must be a JSON object")
            rows.append((idx, item))
        return rows

    if fmt == "csv":
        reader = csv.DictReader(io.StringIO(stripped))
        if reader.fieldnames is None:
            return []
        return [(idx, dict(row)) for idx, row in enumerate(reader, start=1)]

    raise ValueError(f"Unsupported import format: {fmt}")


def _normalize_row(
    db: DbSession,
    row: dict[str, Any],
    *,
    fmt: ImportFormat,
    source_name: str | None,
) -> UsageEventCreate:
    provider = str(row.get("provider") or "").strip()
    model = str(row.get("model") or "").strip()
    if not provider or not model:
        raise ValueError("provider and model are required")

    input_tokens = _parse_int_field(row.get("input_tokens"))
    output_tokens = _parse_int_field(row.get("output_tokens"))
    cached_tokens = _parse_int_field(row.get("cached_tokens"))
    reasoning_tokens = _parse_int_field(row.get("reasoning_tokens"))
    total_tokens = _parse_int_field(row.get("total_tokens"))
    duration_ms = _parse_int_field(row.get("inference_duration_ms"))

    started_at = _parse_timestamp(row.get("started_at") or row.get("timestamp"))
    completed_raw = row.get("completed_at")
    completed_at = _parse_timestamp(completed_raw) if completed_raw not in (None, "") else None

    project_id = _parse_int_field(row.get("project_id"))
    if project_id is None and isinstance(row.get("project"), str) and row["project"].strip():
        proj = db.scalar(select(Project).where(Project.name == row["project"].strip()))
        if proj is not None:
            project_id = proj.id

    session_id = _parse_int_field(row.get("session_id"))
    agent = str(row["agent"]).strip() if row.get("agent") not in (None, "") else None
    event_id = str(row["event_id"]).strip() if row.get("event_id") not in (None, "") else None

    original_source = str(row.get("tracking_source") or row.get("source") or f"file_import:{fmt}").strip()
    metadata = row.get("metadata") if isinstance(row.get("metadata"), dict) else {}
    merged_meta = {
        **metadata,
        "import_format": fmt,
        "import_source_file": source_name,
        "original_source": original_source,
        "collection_mode": "file_import",
    }

    # Always label imported data as 'imported' (never 'verified')
    return UsageEventCreate(
        event_id=event_id,
        provider=provider,
        model=model,
        agent=agent,
        project_id=project_id,
        session_id=session_id,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cached_tokens=cached_tokens,
        reasoning_tokens=reasoning_tokens,
        total_tokens=total_tokens,
        inference_duration_ms=duration_ms,
        started_at=started_at,
        completed_at=completed_at,
        tracking_source=f"import_{fmt}",
        accuracy_status="imported",
        metadata=merged_meta,
    )


def preview_import(
    db: DbSession,
    *,
    fmt: ImportFormat,
    content: str,
    source_name: str | None = None,
) -> ImportPreviewResult:
    try:
        raw_rows = _parse_raw_rows(fmt, content)
    except (ValueError, json.JSONDecodeError) as exc:
        return ImportPreviewResult(
            format=fmt,
            total_rows=0,
            valid_count=0,
            invalid_count=1,
            duplicate_count=0,
            invalid_rows=[ImportRowIssue(row=1, reason=str(exc))],
        )

    valid_events: list[UsageEventCreate] = []
    invalid_rows: list[ImportRowIssue] = []
    seen_keys: set[str] = set()
    duplicate_count = 0

    for row_num, raw in raw_rows:
        try:
            ev = _normalize_row(db, raw, fmt=fmt, source_name=source_name)
        except (ValueError, ValidationError) as exc:
            invalid_rows.append(ImportRowIssue(row=row_num, reason=str(exc)))
            continue

        key = _dedupe_key(ev)
        if key in seen_keys or db.scalar(select(UsageEvent.id).where(UsageEvent.dedupe_key == key)) is not None:
            duplicate_count += 1
            continue
        seen_keys.add(key)
        valid_events.append(ev)

    samples = [
        {
            "provider": e.provider,
            "model": e.model,
            "input_tokens": e.input_tokens,
            "output_tokens": e.output_tokens,
            "total_tokens": e.total_tokens,
            "started_at": e.started_at.isoformat(),
            "accuracy_status": e.accuracy_status,
        }
        for e in valid_events[:10]
    ]

    return ImportPreviewResult(
        format=fmt,
        total_rows=len(raw_rows),
        valid_count=len(valid_events),
        invalid_count=len(invalid_rows),
        duplicate_count=duplicate_count,
        invalid_rows=invalid_rows,
        sample_events=samples,
        validated_events=valid_events,
    )


def commit_import(
    db: DbSession,
    *,
    fmt: ImportFormat,
    content: str,
    source_name: str | None = None,
) -> dict[str, Any]:
    preview = preview_import(db, fmt=fmt, content=content, source_name=source_name)
    imported_count = 0
    extra_duplicates = 0

    for ev in preview.validated_events:
        _, created = ingest_event(db, ev)
        if created:
            imported_count += 1
        else:
            extra_duplicates += 1

    total_duplicates = preview.duplicate_count + extra_duplicates
    record_activity(
        db,
        event_type="usage_imported",
        description=f"Imported {imported_count} event(s) from {source_name or fmt.upper()} ({total_duplicates} duplicates, {preview.invalid_count} invalid)",
        metadata={
            "format": fmt,
            "source_name": source_name,
            "imported_count": imported_count,
            "duplicate_count": total_duplicates,
            "invalid_count": preview.invalid_count,
        },
    )

    return {
        "format": fmt,
        "source_name": source_name,
        "total_rows": preview.total_rows,
        "valid_count": preview.valid_count,
        "invalid_count": preview.invalid_count,
        "duplicate_count": total_duplicates,
        "imported_count": imported_count,
        "invalid_rows": [{"row": r.row, "reason": r.reason} for r in preview.invalid_rows],
    }


def list_import_history(db: DbSession, *, limit: int = 20) -> list[dict[str, Any]]:
    rows = (
        db.scalars(
            select(ActivityEvent)
            .where(ActivityEvent.event_type == "usage_imported")
            .order_by(ActivityEvent.occurred_at.desc(), ActivityEvent.id.desc())
            .limit(limit)
        )
        .all()
    )
    return [
        {
            "id": r.id,
            "occurred_at": r.occurred_at.replace(tzinfo=timezone.utc).isoformat() if r.occurred_at.tzinfo is None else r.occurred_at.isoformat(),
            "description": r.description,
            **(r.event_metadata or {}),
        }
        for r in rows
    ]
