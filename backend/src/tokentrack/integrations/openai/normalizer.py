"""Telemetry normalizer for OpenAI Chat Completions and Responses APIs."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from tokentrack.integrations.base import NormalizedTelemetry
from tokentrack.integrations.helpers import duration_ms, int_or_none


def normalize_openai_usage(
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
    """Normalize OpenAI Chat Completions or Responses API usage metadata."""
    resolved_completed = completed_at or datetime.now(timezone.utc)
    usage = payload.get("usage") if isinstance(payload.get("usage"), dict) else {}
    model = payload.get("model")
    resolved_model = model.strip() if isinstance(model, str) and model.strip() else model_fallback

    # Chat Completions uses prompt_tokens / completion_tokens; Responses API uses input_tokens / output_tokens
    input_tokens = int_or_none(usage.get("input_tokens"))
    if input_tokens is None:
        input_tokens = int_or_none(usage.get("prompt_tokens"))

    output_tokens = int_or_none(usage.get("output_tokens"))
    if output_tokens is None:
        output_tokens = int_or_none(usage.get("completion_tokens"))

    total_tokens = int_or_none(usage.get("total_tokens"))
    if total_tokens is None and input_tokens is not None and output_tokens is not None:
        total_tokens = input_tokens + output_tokens

    input_details = usage.get("input_tokens_details") or usage.get("prompt_tokens_details") or {}
    output_details = usage.get("output_tokens_details") or usage.get("completion_tokens_details") or {}
    cached_tokens = int_or_none(input_details.get("cached_tokens")) if isinstance(input_details, dict) else None
    reasoning_tokens = int_or_none(output_details.get("reasoning_tokens")) if isinstance(output_details, dict) else None

    partial = interrupted or input_tokens is None or output_tokens is None
    response_id = payload.get("id") if isinstance(payload.get("id"), str) else None

    return NormalizedTelemetry(
        provider="OpenAI",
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
        tracking_source="openai_api",
        request_id=request_id or response_id,
        partial_telemetry=partial,
        interrupted=interrupted,
        error=error,
        provider_metadata={"openai": {"response_id": response_id, "usage_raw": usage}},
    )
