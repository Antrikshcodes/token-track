"""Shared HTTP/SSE/telemetry helpers for cloud provider adapters."""
from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import datetime, timezone

import httpx


def int_or_none(value: object) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return None


def duration_ms(started_at: datetime, completed_at: datetime | None = None) -> int:
    end = completed_at or datetime.now(timezone.utc)
    return max(0, int((end - started_at).total_seconds() * 1000))


def extract_http_error(response: httpx.Response) -> str:
    try:
        body = response.json()
        if isinstance(body, dict):
            err = body.get("error")
            if isinstance(err, dict) and isinstance(err.get("message"), str):
                return err["message"]
            if isinstance(err, str):
                return err
            if isinstance(body.get("message"), str):
                return body["message"]
    except ValueError:
        pass
    text = response.text.strip()
    return text[:200] if text else f"HTTP {response.status_code}"


def iter_sse_events(lines: Iterator[str]) -> Iterator[tuple[str | None, dict | None, str]]:
    """Yield (event_name, parsed_json_or_none, raw_line) for SSE streams."""
    current_event: str | None = None
    for raw in lines:
        line = raw.rstrip("\r\n")
        if not line:
            current_event = None
            continue
        if line.startswith("event:"):
            current_event = line[len("event:"):].strip()
            continue
        if line.startswith("data:"):
            data_str = line[len("data:"):].strip()
            if data_str == "[DONE]":
                yield current_event, None, line
                continue
            try:
                parsed = json.loads(data_str)
            except json.JSONDecodeError:
                yield current_event, None, line
                continue
            yield current_event, parsed if isinstance(parsed, dict) else None, line
