"""Pydantic schemas for TokenTrack's Ollama integration API."""
from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field

from tokentrack.ollama.interfaces import OllamaConnectionStatus


class OllamaTestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    host: str | None = Field(default=None, min_length=1, max_length=120)
    port: int | None = Field(default=None, ge=1, le=65535)
    base_url: str | None = Field(default=None, min_length=1, max_length=240)
    timeout_seconds: float | None = Field(default=None, gt=0, le=60)
    apply: bool = False


class OllamaStatusResponse(BaseModel):
    status: OllamaConnectionStatus
    endpoint: str
    reachable: bool
    version: str | None = None
    installed_model_count: int = 0
    last_checked_at: datetime | None = None
    last_synced_at: datetime | None = None
    last_error: str | None = None
    collection_scope: str = "instrumented_local_requests"
    observation_note: str = (
        "TokenTrack records usage from requests routed through TokenTrack or explicitly ingested via "
        "/api/usage/events. Unrelated external apps calling Ollama directly are not automatically observed."
    )


class OllamaModelRead(BaseModel):
    id: int
    model_name: str
    model_identifier: str
    family: str | None = None
    parameter_size: str | None = None
    quantization_level: str | None = None
    model_format: str | None = None
    size_bytes: int | None = None
    digest: str | None = None
    modified_at: datetime | None = None
    is_installed: bool
    last_seen_at: datetime | None = None


class OllamaSyncResponse(BaseModel):
    status: OllamaConnectionStatus
    endpoint: str
    synced_at: datetime | None = None
    models_discovered: int
    models_added: int
    models_updated: int
    models_removed: int
    error: str | None = None


class OllamaUsageOverview(BaseModel):
    total_input_tokens: int
    total_output_tokens: int
    total_tokens: int
    total_requests: int
    average_inference_duration_ms: float | None = None
    verified_requests: int
    partial_or_unavailable_requests: int


class OllamaModelUsageRead(BaseModel):
    model_id: int
    model_name: str
    model_identifier: str
    family: str | None = None
    parameter_size: str | None = None
    quantization_level: str | None = None
    is_installed: bool
    input_tokens: int
    output_tokens: int
    total_tokens: int
    request_count: int
    average_inference_duration_ms: float | None = None
    unknown_token_events: int


class OllamaUsageResponse(BaseModel):
    overview: OllamaUsageOverview
    models: list[OllamaModelUsageRead]


class OllamaActivityItem(BaseModel):
    id: int
    event_id: str
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    total_tokens: int | None = None
    inference_duration_ms: int | None = None
    started_at: datetime
    completed_at: datetime | None = None
    tracking_source: str
    accuracy_status: str
    partial_telemetry: bool = False
    stream: bool = False
    endpoint: str | None = None
    error: str | None = None


class OllamaActivityResponse(BaseModel):
    items: list[OllamaActivityItem]
    total: int
    limit: int
    offset: int


class OllamaProxyRequest(BaseModel):
    model_config = ConfigDict(extra="allow")

    model: str = Field(min_length=1, max_length=180)
    stream: bool = False
    request_id: str | None = Field(default=None, min_length=1, max_length=240)
    project_id: int | None = Field(default=None, gt=0)
    session_id: int | None = Field(default=None, gt=0)
    agent: str | None = Field(default=None, min_length=1, max_length=120)

    def to_ollama_payload(self) -> dict[str, Any]:
        excluded = {"request_id", "project_id", "session_id", "agent"}
        return self.model_dump(exclude=excluded, exclude_none=True)
