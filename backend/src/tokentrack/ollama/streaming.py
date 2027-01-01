"""Streaming NDJSON telemetry collector for Ollama responses."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Literal

from tokentrack.ollama.interfaces import OllamaTelemetry
from tokentrack.ollama.telemetry import parse_generation_telemetry


class StreamingTelemetryCollector:
    """Accumulates Ollama NDJSON stream chunks and produces one telemetry summary."""

    def __init__(
        self,
        *,
        model_fallback: str,
        endpoint_type: Literal["generate", "chat"],
        started_at: datetime | None = None,
        request_id: str | None = None,
    ):
        self.model_fallback = model_fallback
        self.endpoint_type = endpoint_type
        self.started_at = started_at or datetime.now(timezone.utc)
        self.request_id = request_id
        self.chunk_count = 0
        self.malformed_chunks = 0
        self._last_payload: dict = {}
        self._final_payload: dict | None = None
        self._stream_error: str | None = None

    def process_line(self, raw_line: str | bytes) -> dict | None:
        line = raw_line.decode("utf-8", errors="replace") if isinstance(raw_line, bytes) else raw_line
        stripped = line.strip()
        if not stripped:
            return None
        try:
            chunk = json.loads(stripped)
        except json.JSONDecodeError:
            self.malformed_chunks += 1
            return None
        if not isinstance(chunk, dict):
            self.malformed_chunks += 1
            return None

        self.chunk_count += 1
        self._last_payload = chunk
        if isinstance(chunk.get("error"), str):
            self._stream_error = chunk["error"]
        if chunk.get("done") is True:
            self._final_payload = chunk
        return chunk

    def finalize(self, *, interrupted: bool = False, error: str | None = None) -> OllamaTelemetry:
        completed_at = datetime.now(timezone.utc)
        payload = self._final_payload or self._last_payload or {}
        is_interrupted = interrupted or self._final_payload is None
        combined_error = error or self._stream_error
        if self.malformed_chunks and not combined_error:
            combined_error = f"Encountered {self.malformed_chunks} malformed stream chunk(s)."

        return parse_generation_telemetry(
            payload,
            model_fallback=self.model_fallback,
            endpoint_type=self.endpoint_type,
            stream=True,
            started_at=self.started_at,
            completed_at=completed_at,
            interrupted=is_interrupted,
            error=combined_error,
            request_id=self.request_id,
        )
