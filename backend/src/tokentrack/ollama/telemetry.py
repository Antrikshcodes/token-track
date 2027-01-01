"""Telemetry parser for Ollama /api/generate and /api/chat responses."""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Literal

from tokentrack.ollama.interfaces import OllamaTelemetry


def ns_to_ms(value: int | None) -> int | None:
    """Convert Ollama nanosecond duration to integer milliseconds, preserving None."""
    if value is None or isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return round(value / 1_000_000)


def _int_or_none(value: object) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool) and value >= 0:
        return value
    return None


def parse_generation_telemetry(
    payload: dict,
    *,
    model_fallback: str,
    endpoint_type: Literal["generate", "chat"],
    stream: bool,
    started_at: datetime,
    completed_at: datetime | None = None,
    interrupted: bool = False,
    error: str | None = None,
    request_id: str | None = None,
) -> OllamaTelemetry:
    """Extract verified or partial telemetry from an Ollama response payload.

    - Preserves actual zero values (0 != None).
    - Never fabricates missing token counts.
    - Converts nanosecond durations to milliseconds while retaining raw ns values.
    """
    model = payload.get("model")
    resolved_model = model.strip() if isinstance(model, str) and model.strip() else model_fallback

    input_tokens = _int_or_none(payload.get("prompt_eval_count"))
    output_tokens = _int_or_none(payload.get("eval_count"))
    total_tokens = input_tokens + output_tokens if input_tokens is not None and output_tokens is not None else None

    total_duration_ns = _int_or_none(payload.get("total_duration"))
    load_duration_ns = _int_or_none(payload.get("load_duration"))
    prompt_eval_duration_ns = _int_or_none(payload.get("prompt_eval_duration"))
    eval_duration_ns = _int_or_none(payload.get("eval_duration"))

    inference_duration_ms = ns_to_ms(total_duration_ns)
    if inference_duration_ms is None and (prompt_eval_duration_ns is not None or eval_duration_ns is not None):
        inference_duration_ms = ns_to_ms((prompt_eval_duration_ns or 0) + (eval_duration_ns or 0))

    done = bool(payload.get("done", False))
    done_reason = payload.get("done_reason") if isinstance(payload.get("done_reason"), str) else None

    missing_fields: list[str] = []
    if input_tokens is None:
        missing_fields.append("prompt_eval_count")
    if output_tokens is None:
        missing_fields.append("eval_count")
    if total_duration_ns is None:
        missing_fields.append("total_duration")

    partial_telemetry = interrupted or not done or input_tokens is None or output_tokens is None
    resolved_completed = completed_at or datetime.now(timezone.utc)
    if resolved_completed < started_at:
        resolved_completed = started_at

    return OllamaTelemetry(
        model=resolved_model,
        endpoint_type=endpoint_type,
        stream=stream,
        started_at=started_at,
        completed_at=resolved_completed,
        input_tokens=input_tokens,
        output_tokens=output_tokens,
        total_tokens=total_tokens,
        inference_duration_ms=inference_duration_ms,
        total_duration_ns=total_duration_ns,
        load_duration_ns=load_duration_ns,
        prompt_eval_duration_ns=prompt_eval_duration_ns,
        eval_duration_ns=eval_duration_ns,
        done=done,
        done_reason=done_reason,
        partial_telemetry=partial_telemetry,
        interrupted=interrupted,
        error=error or (payload.get("error") if isinstance(payload.get("error"), str) else None),
        missing_fields=missing_fields,
        request_id=request_id,
    )
