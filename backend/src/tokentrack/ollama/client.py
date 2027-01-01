"""HTTP client for a local Ollama instance."""
from __future__ import annotations

import time
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import datetime, timezone

import httpx

from tokentrack.config import settings
from tokentrack.ollama.interfaces import OllamaEndpointConfig, OllamaHealthStatus, OllamaModelInfo


class OllamaClientError(Exception):
    """Base error for Ollama HTTP client failures."""

    def __init__(self, message: str, *, code: str = "ollama_error", status_code: int | None = None):
        super().__init__(message)
        self.code = code
        self.status_code = status_code


class OllamaConnectionError(OllamaClientError):
    """Raised when Ollama is unreachable or refuses connections."""

    def __init__(self, message: str):
        super().__init__(message, code="ollama_unreachable")


class OllamaTimeoutError(OllamaClientError):
    """Raised when an Ollama request exceeds its configured timeout."""

    def __init__(self, message: str):
        super().__init__(message, code="ollama_timeout")


class OllamaResponseError(OllamaClientError):
    """Raised when Ollama returns an error status or invalid JSON."""

    def __init__(self, message: str, *, status_code: int | None = None):
        super().__init__(message, code="ollama_bad_response", status_code=status_code)


def _parse_iso_datetime(value: str | None) -> datetime | None:
    if not value or not isinstance(value, str):
        return None
    normalized = value.strip()
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if parsed.tzinfo is None or parsed.utcoffset() is None:
        return parsed.replace(tzinfo=timezone.utc)
    return parsed.astimezone(timezone.utc)


def _parse_model_entry(entry: dict) -> OllamaModelInfo | None:
    name = entry.get("name") or entry.get("model")
    if not name or not isinstance(name, str):
        return None
    identifier = entry.get("model") if isinstance(entry.get("model"), str) else name
    details = entry.get("details") if isinstance(entry.get("details"), dict) else {}
    families_raw = details.get("families")
    families = [str(item) for item in families_raw] if isinstance(families_raw, list) else []
    size_raw = entry.get("size")
    size_bytes = int(size_raw) if isinstance(size_raw, int) and not isinstance(size_raw, bool) and size_raw >= 0 else None
    return OllamaModelInfo(
        name=name.strip(),
        model_identifier=identifier.strip(),
        family=details.get("family") if isinstance(details.get("family"), str) else None,
        parameter_size=details.get("parameter_size") if isinstance(details.get("parameter_size"), str) else None,
        quantization_level=details.get("quantization_level") if isinstance(details.get("quantization_level"), str) else None,
        model_format=details.get("format") if isinstance(details.get("format"), str) else None,
        size_bytes=size_bytes,
        digest=entry.get("digest") if isinstance(entry.get("digest"), str) else None,
        modified_at=_parse_iso_datetime(entry.get("modified_at")),
        families=families,
    )


class OllamaClient:
    """Thin, timeout-aware HTTP client for Ollama's local REST API."""

    def __init__(self, config: OllamaEndpointConfig | None = None, *, transport: httpx.BaseTransport | None = None):
        self.config = config or OllamaEndpointConfig(
            host=settings.ollama_host,
            port=settings.ollama_port,
            base_url=settings.ollama_base_url,
            timeout_seconds=settings.ollama_timeout_seconds,
            generate_timeout_seconds=settings.ollama_generate_timeout_seconds,
        )
        self._transport = transport

    @property
    def endpoint(self) -> str:
        return self.config.endpoint

    def _client(self, timeout: float | None = None) -> httpx.Client:
        return httpx.Client(
            base_url=self.endpoint,
            timeout=timeout or self.config.timeout_seconds,
            transport=self._transport,
        )

    def check_health(self) -> OllamaHealthStatus:
        checked_at = datetime.now(timezone.utc)
        start = time.perf_counter()
        try:
            with self._client() as client:
                response = client.get("/api/version")
                if response.status_code == 404:
                    response = client.get("/api/tags")
            latency_ms = max(0, int((time.perf_counter() - start) * 1000))
            if response.status_code >= 400:
                return OllamaHealthStatus(
                    status="error",
                    endpoint=self.endpoint,
                    reachable=False,
                    checked_at=checked_at,
                    error=f"Ollama returned HTTP {response.status_code} at {self.endpoint}.",
                    latency_ms=latency_ms,
                )
            version = None
            try:
                body = response.json()
                if isinstance(body, dict) and isinstance(body.get("version"), str):
                    version = body["version"]
            except ValueError:
                pass
            return OllamaHealthStatus(
                status="connected",
                endpoint=self.endpoint,
                reachable=True,
                checked_at=checked_at,
                version=version,
                latency_ms=latency_ms,
            )
        except httpx.TimeoutException:
            return OllamaHealthStatus(
                status="error",
                endpoint=self.endpoint,
                reachable=False,
                checked_at=checked_at,
                error=f"Timed out connecting to Ollama at {self.endpoint} after {self.config.timeout_seconds:.1f}s.",
            )
        except httpx.ConnectError:
            return OllamaHealthStatus(
                status="disconnected",
                endpoint=self.endpoint,
                reachable=False,
                checked_at=checked_at,
                error=f"Ollama is not reachable at {self.endpoint}. Start Ollama or check host/port settings.",
            )
        except httpx.HTTPError as exc:
            return OllamaHealthStatus(
                status="error",
                endpoint=self.endpoint,
                reachable=False,
                checked_at=checked_at,
                error=f"Failed to communicate with Ollama at {self.endpoint}: {exc}",
            )

    def list_models(self) -> list[OllamaModelInfo]:
        try:
            with self._client() as client:
                response = client.get("/api/tags")
        except httpx.TimeoutException as exc:
            raise OllamaTimeoutError(f"Timed out listing Ollama models from {self.endpoint}.") from exc
        except httpx.ConnectError as exc:
            raise OllamaConnectionError(f"Ollama is offline at {self.endpoint}.") from exc
        except httpx.HTTPError as exc:
            raise OllamaConnectionError(f"Failed to query Ollama models at {self.endpoint}: {exc}") from exc

        if response.status_code >= 400:
            raise OllamaResponseError(
                f"Ollama /api/tags returned HTTP {response.status_code}.",
                status_code=response.status_code,
            )
        try:
            payload = response.json()
        except ValueError as exc:
            raise OllamaResponseError("Ollama /api/tags returned invalid JSON.") from exc

        raw_models = payload.get("models") if isinstance(payload, dict) else None
        if not isinstance(raw_models, list):
            raise OllamaResponseError("Ollama /api/tags response is missing a 'models' list.")

        models: list[OllamaModelInfo] = []
        for item in raw_models:
            if isinstance(item, dict):
                parsed = _parse_model_entry(item)
                if parsed is not None:
                    models.append(parsed)
        return models

    def post_json(self, path: str, payload: dict) -> dict:
        body = {**payload, "stream": False}
        try:
            with self._client(timeout=self.config.generate_timeout_seconds) as client:
                response = client.post(path, json=body)
        except httpx.TimeoutException as exc:
            raise OllamaTimeoutError(f"Ollama {path} timed out after {self.config.generate_timeout_seconds:.1f}s.") from exc
        except httpx.ConnectError as exc:
            raise OllamaConnectionError(f"Ollama is offline at {self.endpoint}.") from exc
        except httpx.HTTPError as exc:
            raise OllamaConnectionError(f"Ollama {path} request failed: {exc}") from exc

        if response.status_code >= 400:
            detail = self._extract_error_detail(response)
            raise OllamaResponseError(
                f"Ollama {path} failed with HTTP {response.status_code}: {detail}",
                status_code=response.status_code,
            )
        try:
            data = response.json()
        except ValueError as exc:
            raise OllamaResponseError(f"Ollama {path} returned invalid JSON.") from exc
        if not isinstance(data, dict):
            raise OllamaResponseError(f"Ollama {path} returned an unexpected JSON payload.")
        return data

    @contextmanager
    def stream_lines(self, path: str, payload: dict) -> Iterator[Iterator[str]]:
        body = {**payload, "stream": True}
        try:
            with self._client(timeout=self.config.generate_timeout_seconds) as client:
                with client.stream("POST", path, json=body) as response:
                    if response.status_code >= 400:
                        response.read()
                        detail = self._extract_error_detail(response)
                        raise OllamaResponseError(
                            f"Ollama {path} failed with HTTP {response.status_code}: {detail}",
                            status_code=response.status_code,
                        )
                    yield response.iter_lines()
        except httpx.TimeoutException as exc:
            raise OllamaTimeoutError(f"Ollama {path} stream timed out.") from exc
        except httpx.ConnectError as exc:
            raise OllamaConnectionError(f"Ollama is offline at {self.endpoint}.") from exc
        except OllamaClientError:
            raise
        except httpx.HTTPError as exc:
            raise OllamaConnectionError(f"Ollama {path} stream failed: {exc}") from exc

    @staticmethod
    def _extract_error_detail(response: httpx.Response) -> str:
        try:
            data = response.json()
            if isinstance(data, dict) and isinstance(data.get("error"), str):
                return data["error"]
        except ValueError:
            pass
        text = response.text.strip()
        return text[:200] if text else "unknown error"
