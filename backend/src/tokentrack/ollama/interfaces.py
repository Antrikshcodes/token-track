"""Typed interfaces for TokenTrack's local Ollama integration."""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal

OllamaConnectionStatus = Literal["connected", "disconnected", "connecting", "error"]


@dataclass(slots=True)
class OllamaEndpointConfig:
    """Resolved Ollama server connection configuration."""

    host: str = "127.0.0.1"
    port: int = 11434
    base_url: str | None = None
    timeout_seconds: float = 5.0
    generate_timeout_seconds: float = 120.0

    @property
    def endpoint(self) -> str:
        if self.base_url:
            return self.base_url.rstrip("/")
        return f"http://{self.host}:{self.port}"


@dataclass(slots=True)
class OllamaHealthStatus:
    """Result of an Ollama health check."""

    status: OllamaConnectionStatus
    endpoint: str
    reachable: bool
    checked_at: datetime
    version: str | None = None
    error: str | None = None
    latency_ms: int | None = None


@dataclass(slots=True)
class OllamaModelInfo:
    """Normalized metadata for an Ollama model returned by /api/tags."""

    name: str
    model_identifier: str
    family: str | None = None
    parameter_size: str | None = None
    quantization_level: str | None = None
    model_format: str | None = None
    size_bytes: int | None = None
    digest: str | None = None
    modified_at: datetime | None = None
    families: list[str] = field(default_factory=list)


@dataclass(slots=True)
class OllamaTelemetry:
    """Parsed token and timing telemetry from an Ollama generate or chat response."""

    model: str
    endpoint_type: Literal["generate", "chat"]
    stream: bool
    started_at: datetime
    completed_at: datetime | None
    input_tokens: int | None
    output_tokens: int | None
    total_tokens: int | None
    inference_duration_ms: int | None
    total_duration_ns: int | None = None
    load_duration_ns: int | None = None
    prompt_eval_duration_ns: int | None = None
    eval_duration_ns: int | None = None
    done: bool = False
    done_reason: str | None = None
    partial_telemetry: bool = False
    interrupted: bool = False
    error: str | None = None
    missing_fields: list[str] = field(default_factory=list)
    request_id: str | None = None


@dataclass(slots=True)
class OllamaSyncResult:
    """Summary of synchronizing Ollama's installed models with TokenTrack's database."""

    status: OllamaConnectionStatus
    endpoint: str
    synced_at: datetime | None
    models_discovered: int
    models_added: int
    models_updated: int
    models_removed: int
    error: str | None = None
