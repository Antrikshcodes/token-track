"""Telemetry normalizer for Google Gemini generateContent API."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from tokentrack.integrations.base import NormalizedTelemetry
from tokentrack.integrations.helpers import duration_ms, int_or_none


def normalize_gemini_usage(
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
    """Normalize Google Gemini usageMetadata into universal telemetry."""
    resolved_completed = completed_at or datetime.now(timezone.utc)
    usage = payload.get("usageMetadata") if isinstance(payload.get("usageMetadata"), dict) else {}
    model = payload.get("modelVersion")
    resolved_model = model.strip() if isinstance(model, str) and model.strip() else model_fallback

    input_tokens = int_or_none(usage.get("promptTokenCount"))
    output_tokens = int_or_none(usage.get("candidatesTokenCount"))
    cached_tokens = int_or_none(usage.get("cachedContentTokenCount"))
    reasoning_tokens = int_or_none(usage.get("thoughtsTokenCount"))
    total_tokens = int_or_none(usage.get("totalTokenCount"))
    if total_tokens is None and input_tokens is not None and output_tokens is not None:
        total_tokens = input_tokens + output_tokens

    partial = interrupted or input_tokens is None or output_tokens is None
    response_id = payload.get("responseId") if isinstance(payload.get("responseId"), str) else None

    return NormalizedTelemetry(
        provider="Google Gemini",
        model=resolved_model,
        endpoint=endpoint,
        stream=stream,
        started_at=started_at,
        completed_at=resolved_completed,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        cached_tokens=cached_tokens,
        reasoning_tokens=reasoning_tokens,
        total_tokens=total_tokens,
        inference_duration_ms=duration_ms(started_at, resolved_completed),
        tracking_source="gemini_api",
        request_id=request_id or response_id,
        partial_telemetry=partial,
        interrupted=interrupted,
        error=error,
        provider_metadata={"gemini": {"response_id": response_id, "usage_raw": usage}},
    )
