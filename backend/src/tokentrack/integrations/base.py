"""Base interfaces, normalized telemetry types, and retry policy for provider adapters."""
from __future__ import annotations

import time
from abc import ABC, abstractmethod
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Literal

ProviderName = Literal["openai", "anthropic", "gemini"]


class ProviderClientError(Exception):
    """Base error for cloud provider API failures."""

    def __init__(self, message: str, *, code: str = "provider_error", status_code: int | None = None):
        super().__init__(message)
        self.code = code
        self.status_code = status_code


class ProviderAuthError(ProviderClientError):
    """Raised when provider credentials are missing or rejected."""

    def __init__(self, message: str, *, status_code: int | None = 401):
        super().__init__(message, code="provider_auth_error", status_code=status_code)


class ProviderTimeoutError(ProviderClientError):
    """Raised when a provider HTTP request times out."""

    def __init__(self, message: str):
        super().__init__(message, code="provider_timeout", status_code=504)


@dataclass(slots=True)
class RetryPolicy:
    """Bounded retry policy for idempotent provider reads."""

    max_attempts: int = 2
    base_delay_seconds: float = 0.25
    retry_statuses: tuple[int, ...] = (429, 500, 502, 503, 504)

    def execute(self, fn: Callable[[], Any]) -> Any:
        last_exc: Exception | None = None
        for attempt in range(1, max(1, self.max_attempts) + 1):
            try:
                return fn()
            except ProviderClientError as exc:
                last_exc = exc
                should_retry = exc.status_code in self.retry_statuses or exc.code == "provider_timeout"
                if not should_retry or attempt >= self.max_attempts:
                    raise
                time.sleep(self.base_delay_seconds * attempt)
        if last_exc is not None:  # pragma: no cover
            raise last_exc


@dataclass(slots=True)
class ProviderConnectionResult:
    """Result of testing connectivity and credentials against a provider."""

    provider: str
    status: Literal["connected", "disconnected", "error"]
    reachable: bool
    checked_at: datetime
    endpoint: str
    model_count: int | None = None
    error: str | None = None
    latency_ms: int | None = None


@dataclass(slots=True)
class ProviderModelInfo:
    """Normalized model metadata discovered from a provider."""

    name: str
    model_identifier: str
    family: str | None = None
    model_type: str = "llm"
    context_window: int | None = None
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class NormalizedTelemetry:
    """Provider-agnostic telemetry ready to map to UsageEventCreate."""

    provider: str
    model: str
    endpoint: str
    stream: bool
    started_at: datetime
    completed_at: datetime | None
    input_tokens: int | None
    output_tokens: int | None
    cached_tokens: int | None = None
    reasoning_tokens: int | None = None
    total_tokens: int | None = None
    inference_duration_ms: int | None = None
    tracking_source: str = ""
    request_id: str | None = None
    partial_telemetry: bool = False
    interrupted: bool = False
    error: str | None = None
    provider_metadata: dict[str, Any] = field(default_factory=dict)


class ProviderAdapter(ABC):
    """Abstract adapter implemented by each cloud AI provider."""

    provider_id: str
    display_name: str
    default_endpoint: str
    tracking_source: str

    @abstractmethod
    def test_connection(self, api_key: str | None, *, base_url: str | None = None) -> ProviderConnectionResult:
        """Verify connectivity and credential validity."""

    @abstractmethod
    def list_models(self, api_key: str | None, *, base_url: str | None = None) -> list[ProviderModelInfo]:
        """Discover supported models from the provider API."""

    @abstractmethod
    def invoke_sync(
        self,
        api_key: str | None,
        *,
        model: str,
        payload: dict[str, Any],
        endpoint_type: str | None = None,
        base_url: str | None = None,
        request_id: str | None = None,
    ) -> tuple[dict[str, Any], NormalizedTelemetry]:
        """Execute a synchronous request and return (raw_response, normalized_telemetry)."""

    @abstractmethod
    def invoke_stream(
        self,
        api_key: str | None,
        *,
        model: str,
        payload: dict[str, Any],
        endpoint_type: str | None = None,
        base_url: str | None = None,
        request_id: str | None = None,
    ) -> Iterator[tuple[str, NormalizedTelemetry | None]]:
        """Yield raw SSE/stream chunks; the final item carries NormalizedTelemetry."""
