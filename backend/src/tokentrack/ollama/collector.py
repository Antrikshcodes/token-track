"""Usage event mapping and instrumented collection pipeline for Ollama."""
from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timezone
from typing import Literal

from sqlalchemy.orm import Session

from tokentrack.ollama.client import OllamaClient, OllamaClientError
from tokentrack.ollama.interfaces import OllamaTelemetry
from tokentrack.ollama.monitor import OLLAMA_PROVIDER_NAME
from tokentrack.ollama.streaming import StreamingTelemetryCollector
from tokentrack.ollama.telemetry import ns_to_ms, parse_generation_telemetry
from tokentrack.schemas import UsageEventCreate
from tokentrack.services import ingest_event


def map_telemetry_to_event(
    telemetry: OllamaTelemetry,
    *,
    project_id: int | None = None,
    session_id: int | None = None,
    agent: str | None = None,
) -> UsageEventCreate:
    """Map parsed Ollama telemetry into TokenTrack's universal UsageEventCreate schema."""
    has_verified_tokens = (
        telemetry.done
        and not telemetry.interrupted
        and telemetry.input_tokens is not None
        and telemetry.output_tokens is not None
    )
    accuracy_status = "verified" if has_verified_tokens else "unavailable"

    metadata = {
        "collection_mode": "instrumented_local_request",
        "endpoint": f"/api/{telemetry.endpoint_type}",
        "stream": telemetry.stream,
        "done": telemetry.done,
        "done_reason": telemetry.done_reason,
        "partial_telemetry": telemetry.partial_telemetry,
        "interrupted": telemetry.interrupted,
        "missing_fields": telemetry.missing_fields,
        "durations_ns": {
            "total_duration": telemetry.total_duration_ns,
            "load_duration": telemetry.load_duration_ns,
            "prompt_eval_duration": telemetry.prompt_eval_duration_ns,
            "eval_duration": telemetry.eval_duration_ns,
        },
        "durations_ms": {
            "total_duration_ms": ns_to_ms(telemetry.total_duration_ns),
            "load_duration_ms": ns_to_ms(telemetry.load_duration_ns),
            "prompt_eval_duration_ms": ns_to_ms(telemetry.prompt_eval_duration_ns),
            "eval_duration_ms": ns_to_ms(telemetry.eval_duration_ns),
        },
    }
    if telemetry.error:
        metadata["error"] = telemetry.error

    return UsageEventCreate(
        event_id=telemetry.request_id,
        provider=OLLAMA_PROVIDER_NAME,
        model=telemetry.model,
        agent=agent,
        project_id=project_id,
        session_id=session_id,
        input_tokens=telemetry.input_tokens,
        output_tokens=telemetry.output_tokens,
        total_tokens=telemetry.total_tokens,
        inference_duration_ms=telemetry.inference_duration_ms,
        started_at=telemetry.started_at,
        completed_at=telemetry.completed_at,
        tracking_source="ollama_api",
        accuracy_status=accuracy_status,
        metadata=metadata,
    )


class OllamaUsageCollector:
    """Executes instrumented Ollama requests and persists one deduplicated usage event per request."""

    def __init__(self, client: OllamaClient):
        self.client = client

    def run_sync(
        self,
        db: Session,
        *,
        endpoint_type: Literal["generate", "chat"],
        payload: dict,
        request_id: str | None = None,
        project_id: int | None = None,
        session_id: int | None = None,
        agent: str | None = None,
    ) -> tuple[dict, OllamaTelemetry, bool]:
        model_name = str(payload.get("model", "")).strip() or "unknown"
        started_at = datetime.now(timezone.utc)
        path = f"/api/{endpoint_type}"
        try:
            response_data = self.client.post_json(path, payload)
        except OllamaClientError as exc:
            telemetry = parse_generation_telemetry(
                {},
                model_fallback=model_name,
                endpoint_type=endpoint_type,
                stream=False,
                started_at=started_at,
                completed_at=datetime.now(timezone.utc),
                interrupted=True,
                error=str(exc),
                request_id=request_id,
            )
            event_payload = map_telemetry_to_event(telemetry, project_id=project_id, session_id=session_id, agent=agent)
            ingest_event(db, event_payload)
            raise

        telemetry = parse_generation_telemetry(
            response_data,
            model_fallback=model_name,
            endpoint_type=endpoint_type,
            stream=False,
            started_at=started_at,
            completed_at=datetime.now(timezone.utc),
            request_id=request_id,
        )
        event_payload = map_telemetry_to_event(telemetry, project_id=project_id, session_id=session_id, agent=agent)
        _, created = ingest_event(db, event_payload)
        return response_data, telemetry, created

    def run_stream(
        self,
        db: Session,
        *,
        endpoint_type: Literal["generate", "chat"],
        payload: dict,
        request_id: str | None = None,
        project_id: int | None = None,
        session_id: int | None = None,
        agent: str | None = None,
    ) -> Iterator[str]:
        model_name = str(payload.get("model", "")).strip() or "unknown"
        collector = StreamingTelemetryCollector(
            model_fallback=model_name,
            endpoint_type=endpoint_type,
            request_id=request_id,
        )
        path = f"/api/{endpoint_type}"
        interrupted = False
        error_msg: str | None = None
        try:
            with self.client.stream_lines(path, payload) as lines:
                for line in lines:
                    if not line:
                        continue
                    collector.process_line(line)
                    yield line + "\n"
        except OllamaClientError as exc:
            interrupted = True
            error_msg = str(exc)
            raise
        except GeneratorExit:
            interrupted = True
            error_msg = "Client disconnected before stream completed."
            raise
        finally:
            telemetry = collector.finalize(interrupted=interrupted, error=error_msg)
            event_payload = map_telemetry_to_event(telemetry, project_id=project_id, session_id=session_id, agent=agent)
            ingest_event(db, event_payload)
