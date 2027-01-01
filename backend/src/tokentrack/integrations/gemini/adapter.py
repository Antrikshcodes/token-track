"""Google Gemini API client and provider adapter."""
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
from tokentrack.integrations.gemini.normalizer import normalize_gemini_usage
from tokentrack.integrations.helpers import extract_http_error, iter_sse_events


class GeminiAdapter(ProviderAdapter):
    provider_id = "gemini"
    display_name = "Google Gemini"
    default_endpoint = "https://generativelanguage.googleapis.com/v1beta"
    tracking_source = "gemini_api"

    def __init__(self, *, timeout_seconds: float = 30.0, transport: httpx.BaseTransport | None = None):
        self.timeout_seconds = timeout_seconds
        self._transport = transport
        self._retry = RetryPolicy()

    def _headers(self, api_key: str | None) -> dict[str, str]:
        if not api_key:
            raise ProviderAuthError("Google Gemini API key is not configured.")
        return {"x-goog-api-key": api_key, "Content-Type": "application/json"}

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
                error="Google Gemini API key is not configured.",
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
                raise ProviderTimeoutError("Timed out listing Gemini models.") from exc
            except httpx.HTTPError as exc:
                raise ProviderClientError(f"Failed to reach Gemini API: {exc}") from exc
            if resp.status_code in (401, 403):
                raise ProviderAuthError(f"Gemini rejected credentials: {extract_http_error(resp)}", status_code=resp.status_code)
            if resp.status_code >= 400:
                raise ProviderClientError(f"Gemini /models failed: {extract_http_error(resp)}", status_code=resp.status_code)
            return resp

        response = self._retry.execute(_fetch)
        raw_models = response.json().get("models", [])
        models: list[ProviderModelInfo] = []
        for entry in raw_models:
            if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
                continue
            full_name = entry["name"].strip()
            short_id = full_name.removeprefix("models/")
            display = entry.get("displayName") if isinstance(entry.get("displayName"), str) else short_id
            models.append(
                ProviderModelInfo(
                    name=display,
                    model_identifier=short_id,
                    family="gemini",
                    context_window=entry.get("inputTokenLimit") if isinstance(entry.get("inputTokenLimit"), int) else None,
                    metadata={"supportedGenerationMethods": entry.get("supportedGenerationMethods", [])},
                )
            )
        return models

    @staticmethod
    def _model_path(model: str, *, stream: bool) -> str:
        clean = model.removeprefix("models/")
        action = "streamGenerateContent?alt=sse" if stream else "generateContent"
        return f"/models/{clean}:{action}"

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
        endpoint = self._model_path(model, stream=False)
        started_at = datetime.now(timezone.utc)
        try:
            with self._client(base_url=base_url) as client:
                response = client.post(endpoint, headers=headers, json=payload)
        except httpx.TimeoutException as exc:
            raise ProviderTimeoutError("Gemini generateContent request timed out.") from exc
        except httpx.HTTPError as exc:
            raise ProviderClientError(f"Gemini generateContent request failed: {exc}") from exc

        if response.status_code in (401, 403):
            raise ProviderAuthError(f"Gemini authentication failed: {extract_http_error(response)}", status_code=response.status_code)
        if response.status_code >= 400:
            raise ProviderClientError(f"Gemini generateContent failed: {extract_http_error(response)}", status_code=response.status_code)

        data = response.json()
        telemetry = normalize_gemini_usage(
            data,
            model_fallback=model.removeprefix("models/"),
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
        endpoint = self._model_path(model, stream=True)
        started_at = datetime.now(timezone.utc)
        last_payload: dict[str, Any] = {}
        interrupted = False
        error_msg: str | None = None

        try:
            with self._client(base_url=base_url) as client:
                with client.stream("POST", endpoint, headers=headers, json=payload) as response:
                    if response.status_code in (401, 403):
                        response.read()
                        raise ProviderAuthError(f"Gemini authentication failed: {extract_http_error(response)}", status_code=response.status_code)
                    if response.status_code >= 400:
                        response.read()
                        raise ProviderClientError(f"Gemini streamGenerateContent failed: {extract_http_error(response)}", status_code=response.status_code)
                    for _, parsed, raw_line in iter_sse_events(response.iter_lines()):
                        if parsed is not None:
                            if "usageMetadata" in parsed and isinstance(parsed["usageMetadata"], dict):
                                last_payload = parsed
                            elif "modelVersion" in parsed and "modelVersion" not in last_payload:
                                last_payload["modelVersion"] = parsed["modelVersion"]
                        yield raw_line + "\n", None
        except httpx.TimeoutException as exc:
            interrupted = True
            error_msg = "Gemini stream timed out."
            raise ProviderTimeoutError(error_msg) from exc
        except httpx.HTTPError as exc:
            interrupted = True
            error_msg = f"Gemini stream failed: {exc}"
            raise ProviderClientError(error_msg) from exc
        finally:
            telemetry = normalize_gemini_usage(
                last_payload,
                model_fallback=model.removeprefix("models/"),
                endpoint=endpoint,
                stream=True,
                started_at=started_at,
                request_id=request_id,
                interrupted=interrupted or not bool(last_payload.get("usageMetadata")),
                error=error_msg,
            )
            yield "", telemetry
