"""Telemetry normalizer for Anthropic Messages API."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from tokentrack.integrations.base import NormalizedTelemetry
from tokentrack.integrations.helpers import duration_ms, int_or_none


def normalize_anthropic_usage(
    payload: dict[str, Any],
    *,
    model_fallback: str,
    endpoint: str,
    stream: bool,
    started_at: datetime,
    completed_at: datetime | None = None,
    request_id: str | None = None,
    interrupted: bool = False,
    error: str | None = None,
) -> NormalizedTelemetry:
    """Normalize Anthropic Messages API usage metadata."""
    resolved_completed = completed_at or datetime.now(timezone.utc)
    usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
    model = payload.get("model")
    resolved_model = model.strip() if isinstance(model, str) and model.strip() else model_fallback

    input_tokens = int_or_none(usage.get("input_tokens"))
    output_tokens = int_or_none(usage.get("output_tokens"))
    cache_creation_tokens = int_or_none(usage.get("cache_creation_input_tokens"))
    cache_read_tokens = int_or_none(usage.get("cache_read_input_tokens"))

    total_tokens = (
        input_tokens + output_tokens
        if input_tokens is not None and output_tokens is not None
        else None
    )
    partial = interrupted or input_tokens is None or output_tokens is None
    message_id = payload.get("id") if isinstance(payload.get("id"), str) else None

    return NormalizedTelemetry(
        provider="Anthropic",
        model=resolved_model,
        endpoint=endpoint,
        stream=stream,
        started_at=started_at,
        completed_at=resolved_completed,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cached_tokens=cache_read_tokens,
        total_tokens=total_tokens,
        inference_duration_ms=duration_ms(started_at, resolved_completed),
        tracking_source="anthropic_api",
        request_id=request_id or message_id,
        partial_telemetry=partial,
        interrupted=interrupted,
        error=error,
        provider_metadata={
            "anthropic": {
                "message_id": message_id,
                "cache_creation_input_tokens": cache_creation_tokens,
                "cache_read_input_tokens": cache_read_tokens,
                "usage_raw": usage,
            }
        },
    )
