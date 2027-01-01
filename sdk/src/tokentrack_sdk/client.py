"""Official Python SDK client for TokenTrack."""
from __future__ import annotations

import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Iterable

import httpx

from tokentrack_sdk.exceptions import (
    TokenTrackDuplicateError,
    TokenTrackError,
    TokenTrackUnavailableError,
    TokenTrackValidationError,
)


@dataclass(slots=True)
class UsageRecord:
    """Normalized usage event payload for TokenTrack ingestion."""

    provider: str
    model: str
    input_tokens: int | None = None
    output_tokens: int | None = None
    cached_tokens: int | None = None
    reasoning_tokens: int | None = None
    total_tokens: int | None = None
    inference_duration_ms: int | None = None
    started_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))
    completed_at: datetime | None = None
    agent: str | None = None
    project_id: int | None = None
    project: str | None = None
    session_id: int | None = None
    event_id: str | None = None
    tracking_source: str = "python_sdk"
    accuracy_status: str = "verified"
    cost_usd: float | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_payload(self, *, resolved_project_id: int | None = None) -> dict[str, Any]:
        if not self.provider or not self.provider.strip():
            raise TokenTrackValidationError("provider must not be blank")
        if not self.model or not self.model.strip():
            raise TokenTrackValidationError("model must not be blank")
        if self.accuracy_status == "verified" and (self.input_tokens is None or self.output_tokens is None):
            raise TokenTrackValidationError("verified events require both input_tokens and output_tokens")

        meta = dict(self.metadata)
        if self.project and resolved_project_id is None:
            meta.setdefault("project_name", self.project)
        if self.cost_usd is not None:
            meta.setdefault("cost_usd", self.cost_usd)

        start_ts = self.started_at
        if start_ts.tzinfo is None or start_ts.utcoffset() is None:
            start_ts = start_ts.replace(tzinfo=timezone.utc)

        body: dict[str, Any] = {
            "event_id": self.event_id or f"sdk_{uuid.uuid4().hex}",
            "provider": self.provider.strip(),
            "model": self.model.strip(),
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "cached_tokens": self.cached_tokens,
            "reasoning_tokens": self.reasoning_tokens,
            "total_tokens": self.total_tokens,
            "inference_duration_ms": self.inference_duration_ms,
            "started_at": start_ts.astimezone(timezone.utc).isoformat(),
            "tracking_source": self.tracking_source,
            "accuracy_status": self.accuracy_status,
            "metadata": meta,
        }
        if self.completed_at is not None:
            end_ts = self.completed_at
            if end_ts.tzinfo is None or end_ts.utcoffset() is None:
                end_ts = end_ts.replace(tzinfo=timezone.utc)
            body["completed_at"] = end_ts.astimezone(timezone.utc).isoformat()
        if self.agent:
            body["agent"] = self.agent.strip()
        pid = resolved_project_id if resolved_project_id is not None else self.project_id
        if pid is not None:
            body["project_id"] = pid
        if self.session_id is not None:
            body["session_id"] = self.session_id
        return body


class TokenTrack:
    """Client for submitting AI usage telemetry to a local TokenTrack service."""

    def __init__(
        self,
        base_url: str = "http://127.0.0.1:8000",
        *,
        timeout: float = 10.0,
        max_retries: int = 2,
        retry_backoff_seconds: float = 0.25,
        transport: httpx.BaseTransport | None = None,
    ):
        self.base_url = base_url.rstrip("/")
        self.timeout = timeout
        self.max_retries = max(0, max_retries)
        self.retry_backoff_seconds = max(0.0, retry_backoff_seconds)
        self._transport = transport
        self._project_cache: dict[str, int] = {}

    def _client(self) -> httpx.Client:
        return httpx.Client(base_url=self.base_url, timeout=self.timeout, transport=self._transport)

    def _request_with_retry(self, method: str, path: str, *, json_body: Any = None) -> httpx.Response:
        last_exc: Exception | None = None
        for attempt in range(self.max_retries + 1):
            try:
                with self._client() as client:
                    response = client.request(method, path, json=json_body)
                if response.status_code in (429, 500, 502, 503, 504) and attempt < self.max_retries:
                    time.sleep(self.retry_backoff_seconds * (attempt + 1))
                    continue
                return response
            except (httpx.ConnectError, httpx.TimeoutException) as exc:
                last_exc = exc
                if attempt < self.max_retries:
                    time.sleep(self.retry_backoff_seconds * (attempt + 1))
                    continue
                raise TokenTrackUnavailableError(
                    f"TokenTrack service is unavailable at {self.base_url}: {exc}"
                ) from exc
            except httpx.HTTPError as exc:
                raise TokenTrackUnavailableError(f"HTTP error communicating with TokenTrack: {exc}") from exc
        raise TokenTrackUnavailableError(f"TokenTrack service unavailable: {last_exc}")

    def health(self) -> dict[str, Any]:
        resp = self._request_with_retry("GET", "/api/health")
        if resp.status_code >= 400:
            raise TokenTrackError(f"TokenTrack health check failed with HTTP {resp.status_code}.")
        return resp.json()

    def resolve_project_id(self, project_name: str) -> int | None:
        key = project_name.strip()
        if not key:
            return None
        if key in self._project_cache:
            return self._project_cache[key]
        resp = self._request_with_retry("GET", "/api/projects")
        if resp.status_code == 200:
            for item in resp.json():
                if isinstance(item, dict) and item.get("name") == key and isinstance(item.get("id"), int):
                    self._project_cache[key] = item["id"]
                    return item["id"]
        return None

    def record_usage(
        self,
        *,
        provider: str,
        model: str,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
        cached_tokens: int | None = None,
        reasoning_tokens: int | None = None,
        total_tokens: int | None = None,
        inference_duration_ms: int | None = None,
        started_at: datetime | None = None,
        completed_at: datetime | None = None,
        agent: str | None = None,
        project: str | None = None,
        project_id: int | None = None,
        session_id: int | None = None,
        event_id: str | None = None,
        tracking_source: str = "python_sdk",
        accuracy_status: str = "verified",
        cost_usd: float | None = None,
        metadata: dict[str, Any] | None = None,
        ignore_duplicate: bool = False,
    ) -> dict[str, Any]:
        resolved_pid = project_id
        if resolved_pid is None and project:
            resolved_pid = self.resolve_project_id(project)

        record = UsageRecord(
            provider=provider,
            model=model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cached_tokens=cached_tokens,
            reasoning_tokens=reasoning_tokens,
            total_tokens=total_tokens,
            inference_duration_ms=inference_duration_ms,
            started_at=started_at or datetime.now(timezone.utc),
            completed_at=completed_at,
            agent=agent,
            project_id=resolved_pid,
            project=project,
            session_id=session_id,
            event_id=event_id,
            tracking_source=tracking_source,
            accuracy_status=accuracy_status,
            cost_usd=cost_usd,
            metadata=metadata or {},
        )
        payload = record.to_payload(resolved_project_id=resolved_pid)
        resp = self._request_with_retry("POST", "/api/usage/events", json_body=payload)

        if resp.status_code == 409:
            detail = resp.json().get("detail", {}) if resp.headers.get("content-type", "").startswith("application/json") else {}
            if ignore_duplicate:
                return {"duplicate": True, "event_id": detail.get("event_id") or payload["event_id"]}
            raise TokenTrackDuplicateError(
                "Duplicate usage event rejected by TokenTrack.",
                event_id=detail.get("event_id") or payload["event_id"],
            )
        if resp.status_code == 422:
            raise TokenTrackValidationError(f"TokenTrack rejected event payload: {resp.text}")
        if resp.status_code >= 400:
            raise TokenTrackError(f"TokenTrack returned HTTP {resp.status_code}: {resp.text}")
        return resp.json()

    def record_batch(self, records: Iterable[UsageRecord | dict[str, Any]]) -> dict[str, Any]:
        payloads: list[dict[str, Any]] = []
        for item in records:
            if isinstance(item, UsageRecord):
                pid = item.project_id if item.project_id is not None else (self.resolve_project_id(item.project) if item.project else None)
                payloads.append(item.to_payload(resolved_project_id=pid))
            elif isinstance(item, dict):
                payloads.append(item)
            else:
                raise TokenTrackValidationError("Batch items must be UsageRecord or dict instances.")

        if not payloads:
            return {"inserted": 0, "duplicates": 0, "errors": []}

        resp = self._request_with_retry("POST", "/api/usage/events/batch", json_body={"events": payloads})
        if resp.status_code == 422:
            raise TokenTrackValidationError(f"Batch validation failed: {resp.text}")
        if resp.status_code >= 400:
            raise TokenTrackError(f"Batch submission failed with HTTP {resp.status_code}: {resp.text}")
        return resp.json()
