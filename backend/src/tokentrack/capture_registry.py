"""Central registry for universal capture and developer tool integrations."""
from __future__ import annotations

from datetime import timezone
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.orm import Session as DbSession

from tokentrack.config import settings
from tokentrack.models import UsageEvent


def _event_stats(db: DbSession, sources: tuple[str, ...]) -> tuple[int, str | None]:
    row = db.execute(
        select(func.count(UsageEvent.id), func.max(UsageEvent.started_at)).where(
            UsageEvent.tracking_source.in_(sources)
        )
    ).one()
    count = int(row[0] or 0)
    last_ts = row[1]
    if last_ts is not None:
        if last_ts.tzinfo is None or last_ts.utcoffset() is None:
            last_ts = last_ts.replace(tzinfo=timezone.utc)
        last_iso = last_ts.isoformat()
    else:
        last_iso = None
    return count, last_iso


def list_universal_integrations(db: DbSession) -> list[dict[str, Any]]:
    sdk_count, sdk_last = _event_stats(db, ("python_sdk",))
    proxy_count, proxy_last = _event_stats(db, ("openai_proxy",))
    import_count, import_last = _event_stats(db, ("import_json", "import_jsonl", "import_csv"))
    manual_count, manual_last = _event_stats(db, ("manual", "api", "ollama_api", "openai_api", "anthropic_api", "gemini_api"))

    return [
        {
            "id": "python_sdk",
            "name": "Python SDK",
            "integration_type": "sdk",
            "status": "active" if sdk_count > 0 else "available",
            "capabilities": ["single_event", "batch_submission", "retries", "idempotency"],
            "events_collected": sdk_count,
            "last_event_at": sdk_last,
            "documentation_link": "docs/SDK.md",
            "instructions": "pip install -e ./sdk && initialize TokenTrack(base_url='http://127.0.0.1:8000')",
        },
        {
            "id": "tokentrack_cli",
            "name": "TokenTrack CLI",
            "integration_type": "cli",
            "status": "available",
            "capabilities": ["status", "usage_summary", "diagnostics", "file_import", "json_output"],
            "events_collected": import_count,
            "last_event_at": import_last,
            "documentation_link": "docs/CLI.md",
            "instructions": "Run `tokentrack status`, `tokentrack doctor`, or `tokentrack import usage.jsonl`",
        },
        {
            "id": "openai_proxy",
            "name": "OpenAI-Compatible Proxy",
            "integration_type": "proxy",
            "status": "active" if proxy_count > 0 else "available",
            "capabilities": ["chat_completions", "streaming_usage", "agent_headers", "ssrf_guard"],
            "events_collected": proxy_count,
            "last_event_at": proxy_last,
            "documentation_link": "docs/PROXY.md",
            "instructions": f"Point OpenAI-compatible clients to http://{settings.api_host}:{settings.api_port}/v1 (upstream: {settings.proxy_upstream_url})",
        },
        {
            "id": "file_import",
            "name": "File Import (JSON / JSONL / CSV)",
            "integration_type": "import",
            "status": "active" if import_count > 0 else "available",
            "capabilities": ["json", "jsonl", "csv", "preview_validation", "deduplication"],
            "events_collected": import_count,
            "last_event_at": import_last,
            "documentation_link": "docs/IMPORTS.md",
            "instructions": "Upload or paste JSON, JSONL, or CSV files via the Import tab or `tokentrack import`.",
        },
        {
            "id": "manual_api",
            "name": "Direct Event Ingestion API",
            "integration_type": "api",
            "status": "active" if manual_count > 0 else "available",
            "capabilities": ["rest_post", "batch_post", "deduplication"],
            "events_collected": manual_count,
            "last_event_at": manual_last,
            "documentation_link": "docs/DEVELOPMENT.md",
            "instructions": "POST usage payloads to /api/usage/events or /api/usage/events/batch.",
        },
    ]
