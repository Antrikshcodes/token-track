"""OpenAI API client and provider adapter."""
from __future__ import annotations

import time
from collections.abc import Iterator
from datetime import datetime, timezone
from typing import Any

import httpx

from tokentrack.integrations.base import (
    NormalizedTelemetry,
    ProviderAdapter,
    ProviderAuthError,
    ProviderClientError,
    ProviderConnectionResult,
    ProviderModelInfo,
    ProviderTimeoutError,
    RetryPolicy,
)
from tokentrack.integrations.helpers import extract_http_error, iter_sse_events
from tokentrack.integrations.openai.normalizer import normalize_openai_usage


class OpenAIAdapter(ProviderAdapter):
    provider_id = "openai"
    display_name = "OpenAI"
    default_endpoint = "https://api.openai.com/v1"
    tracking_source = "openai_api"

    def __init__(self, *, timeout_seconds: float = 30.0, transport: httpx.BaseTransport | None = None):
        self.timeout_seconds = timeout_seconds
        self._transport = transport
        self._retry = RetryPolicy()

    def _headers(self, api_key: str | None) -> dict[str, str]:
        if not api_key:
            raise ProviderAuthError("OpenAI API key is not configured.")
        return {"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"}

    def _client(self, base_url: str | None = None, timeout: float | None = None) -> httpx.Client:
        return httpx.Client(
            base_url=(base_url or self.default_endpoint).rstrip("/"),
            timeout=timeout or self.timeout_seconds,
            transport=self._transport,
        )

    def test_connection(self, api_key: str | None, *, base_url: str | None = None) -> ProviderConnectionResult:
        checked_at = datetime.now(timezone.utc)
        endpoint = (base_url or self.default_endpoint).rstrip("/")
        if not api_key:
            return ProviderConnectionResult(
                provider=self.display_name,
                status="disconnected",
                reachable=False,
                checked_at=checked_at,
                endpoint=endpoint,
                error="OpenAI API key is not configured.",
            )
        start = time.perf_counter()
        try:
            models = self.list_models(api_key, base_url=endpoint)
            latency_ms = max(0, int((time.perf_counter() - start) * 1000))
            return ProviderConnectionResult(
                provider=self.display_name,
                status="connected",
                reachable=True,
                checked_at=checked_at,
                endpoint=endpoint,
                model_count=len(models),
                latency_ms=latency_ms,
            )
        except ProviderClientError as exc:
            return ProviderConnectionResult(
                provider=self.display_name,
                status="error",
                reachable=False,
                checked_at=checked_at,
                endpoint=endpoint,
                error=str(exc),
            )

    def list_models(self, api_key: str | None, *, base_url: str | None = None) -> list[ProviderModelInfo]:
        headers = self._headers(api_key)

        def _fetch() -> httpx.Response:
            try:
                with self._client(base_url=base_url) as client:
                    resp = client.get("/models", headers=headers)
            except httpx.TimeoutException as exc:
                raise ProviderTimeoutError("Timed out listing OpenAI models.") from exc
            except httpx.HTTPError as exc:
                raise ProviderClientError(f"Failed to reach OpenAI API: {exc}") from exc
            if resp.status_code in (401, 403):
                raise ProviderAuthError(f"OpenAI rejected credentials: {extract_http_error(resp)}", status_code=resp.status_code)
            if resp.status_code >= 400:
                raise ProviderClientError(f"OpenAI /models failed: {extract_http_error(resp)}", status_code=resp.status_code)
            return resp

        response = self._retry.execute(_fetch)
        data = response.json().get("data", [])
        models: list[ProviderModelInfo] = []
        for entry in data:
            if isinstance(entry, dict) and isinstance(entry.get("id"), str):
                model_id = entry["id"].strip()
                models.append(
                    ProviderModelInfo(
                        name=model_id,
                        model_identifier=model_id,
                        family="openai",
                        metadata={"owned_by": entry.get("owned_by")},
                    )
                )
        return models

    def _resolve_endpoint(self, endpoint_type: str | None) -> str:
        if endpoint_type == "responses":
            return "/responses"
        return "/chat/completions"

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
        headers = self._headers(api_key)
        endpoint = self._resolve_endpoint(endpoint_type)
        body = {**payload, "model": model, "stream": False}
        started_at = datetime.now(timezone.utc)
        try:
            with self._client(base_url=base_url) as client:
                response = client.post(endpoint, headers=headers, json=body)
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError(f"OpenAI {endpoint} request timed out.") from exc
        except httpx.HTTPError as exc:
            raise ProviderClientError(f"OpenAI {endpoint} request failed: {exc}") from exc

        if response.status_code in (401, 403):
            raise ProviderAuthError(f"OpenAI authentication failed: {extract_http_error(response)}", status_code=response.status_code)
        if response.status_code >= 400:
            raise ProviderClientError(f"OpenAI {endpoint} failed: {extract_http_error(response)}", status_code=response.status_code)

        data = response.json()
        telemetry = normalize_openai_usage(
            data,
            model_fallback=model,
            endpoint=endpoint,
            stream=False,
            started_at=started_at,
            request_id=request_id,
        )
        return data, telemetry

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
        headers = self._headers(api_key)
        endpoint = self._resolve_endpoint(endpoint_type)
        body = {**payload, "model": model, "stream": True}
        if endpoint == "/chat/completions":
            stream_opts = dict(body.get("stream_options") or {})
            stream_opts.setdefault("include_usage", True)
            body["stream_options"] = stream_opts

        started_at = datetime.now(timezone.utc)
        final_payload: dict[str, Any] = {}
        interrupted = False
        error_msg: str | None = None

        try:
            with self._client(base_url=base_url) as client:
                with client.stream("POST", endpoint, headers=headers, json=body) as response:
                    if response.status_code in (401, 403):
                        response.read()
                        raise ProviderAuthError(f"OpenAI authentication failed: {extract_http_error(response)}", status_code=response.status_code)
                    if response.status_code >= 400:
                        response.read()
                        raise ProviderClientError(f"OpenAI {endpoint} failed: {extract_http_error(response)}", status_code=response.status_code)
                    for event_name, parsed, raw_line in iter_sse_events(response.iter_lines()):
                        if parsed is not None:
                            if "usage" in parsed and isinstance(parsed["usage"], dict):
                                final_payload = parsed
                            elif event_name == "response.completed" and isinstance(parsed.get("response"), dict):
                                final_payload = parsed["response"]
                            elif "model" in parsed and "model" not in final_payload:
                                final_payload["model"] = parsed["model"]
                            if "id" in parsed and "id" not in final_payload:
                                final_payload["id"] = parsed["id"]
                        yield raw_line + "\n", None
        except httpx.TimeoutException as exc:
            interrupted = True
            error_msg = "OpenAI stream timed out."
            raise ProviderTimeoutError(error_msg) from exc
        except httpx.HTTPError as exc:
            interrupted = True
            error_msg = f"OpenAI stream failed: {exc}"
            raise ProviderClientError(error_msg) from exc
        finally:
            telemetry = normalize_openai_usage(
                final_payload,
                model_fallback=model,
                endpoint=endpoint,
                stream=True,
                started_at=started_at,
                request_id=request_id,
                interrupted=interrupted or not bool(final_payload.get("usage")),
                error=error_msg,
            )
            yield "", telemetry
