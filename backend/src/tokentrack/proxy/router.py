"""OpenAI-compatible local proxy router (/v1/chat/completions, /v1/models)."""
from __future__ import annotations

import json
import uuid
from datetime import datetime, timezone
from typing import Any
from urllib.parse import urlparse

import httpx
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.orm import Session as DbSession

from tokentrack.config import settings
from tokentrack.database import get_session
from tokentrack.integrations.credentials import CredentialManager
from tokentrack.integrations.helpers import iter_sse_events
from tokentrack.integrations.openai.normalizer import normalize_openai_usage
from tokentrack.models import Project
from tokentrack.schemas import UsageEventCreate
from tokentrack.services import ingest_event

router = APIRouter(prefix="/v1", tags=["proxy"])

_proxy_transport: httpx.BaseTransport | None = None
_proxy_credentials = CredentialManager()


def get_proxy_transport() -> httpx.BaseTransport | None:
    return _proxy_transport


def get_proxy_credentials() -> CredentialManager:
    return _proxy_credentials


def validate_upstream_url(url: str) -> str:
    """Prevent arbitrary upstream URL / SSRF abuse by enforcing scheme and host allowlist."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise HTTPException(
            status_code=400,
            detail={"code": "invalid_upstream_url", "message": "Proxy upstream URL must be a valid http(s) URL"},
        )
    allowed = {h.strip().casefold() for h in settings.proxy_allowed_hosts.split(",") if h.strip()}
    if parsed.hostname.casefold() not in allowed:
        raise HTTPException(
            status_code=403,
            detail={
                "code": "upstream_host_not_allowed",
                "message": f"Upstream host '{parsed.hostname}' is not in TOKENTRACK_PROXY_ALLOWED_HOSTS",
            },
        )
    return url.rstrip("/")


def _resolve_project_id(db: DbSession, project_header: str | None) -> int | None:
    if not project_header:
        return None
    clean = project_header.strip()
    if clean.isdecimal():
        return int(clean)
    proj = db.scalar(select(Project).where(Project.name == clean))
    return proj.id if proj else None


def _record_proxy_usage(
    db: DbSession,
    *,
    payload: dict[str, Any],
    model_fallback: str,
    stream: bool,
    started_at: datetime,
    request_id: str,
    agent: str | None,
    project_id: int | None,
    session_id: int | None,
    interrupted: bool = False,
    error: str | None = None,
) -> None:
    tel = normalize_openai_usage(
        payload,
        model_fallback=model_fallback,
        endpoint="/v1/chat/completions",
        stream=stream,
        started_at=started_at,
        request_id=request_id,
        interrupted=interrupted,
        error=error,
    )
    has_verified = not tel.interrupted and tel.input_tokens is not None and tel.output_tokens is not None
    event = UsageEventCreate(
        event_id=tel.request_id,
        provider="OpenAI",
        model=tel.model,
        agent=agent.strip() if agent else None,
        project_id=project_id,
        session_id=session_id,
        input_tokens=tel.input_tokens,
        output_tokens=tel.output_tokens,
        cached_tokens=tel.cached_tokens,
        reasoning_tokens=tel.reasoning_tokens,
        total_tokens=tel.total_tokens,
        inference_duration_ms=tel.inference_duration_ms,
        started_at=tel.started_at,
        completed_at=tel.completed_at,
        tracking_source="openai_proxy",
        accuracy_status="verified" if has_verified else "unavailable",
        metadata={
            "collection_mode": "openai_compatible_proxy",
            "stream": stream,
            "partial_telemetry": tel.partial_telemetry,
            "interrupted": tel.interrupted,
            **({"error": tel.error} if tel.error else {}),
        },
    )
    ingest_event(db, event)


def _upstream_headers(authorization: str | None, credentials: CredentialManager) -> dict[str, str]:
    if authorization and authorization.strip():
        return {"Authorization": authorization.strip(), "Content-Type": "application/json"}
    stored_key, _, _ = credentials.get_secret("openai")
    if stored_key:
        return {"Authorization": f"Bearer {stored_key}", "Content-Type": "application/json"}
    raise HTTPException(
        status_code=401,
        detail={"code": "missing_authorization", "message": "Provide an Authorization header or configure OpenAI credentials"},
    )


@router.get("/models")
def proxy_list_models(
    authorization: str | None = Header(default=None),
    transport: httpx.BaseTransport | None = Depends(get_proxy_transport),
    credentials: CredentialManager = Depends(get_proxy_credentials),
):
    upstream = validate_upstream_url(settings.proxy_upstream_url)
    headers = _upstream_headers(authorization, credentials)
    try:
        with httpx.Client(base_url=upstream, timeout=30.0, transport=transport) as client:
            resp = client.get("/models", headers=headers)
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail={"code": "upstream_unreachable", "message": f"Upstream unreachable: {exc}"}) from exc
    if resp.status_code >= 400:
        raise HTTPException(status_code=resp.status_code, detail={"code": "upstream_error", "message": f"Upstream returned HTTP {resp.status_code}"})
    return resp.json()


@router.post("/chat/completions")
async def proxy_chat_completions(
    request: Request,
    authorization: str | None = Header(default=None),
    x_tokentrack_agent: str | None = Header(default=None),
    x_tokentrack_project: str | None = Header(default=None),
    x_tokentrack_session_id: int | None = Header(default=None),
    db: DbSession = Depends(get_session),
    transport: httpx.BaseTransport | None = Depends(get_proxy_transport),
    credentials: CredentialManager = Depends(get_proxy_credentials),
):
    raw_body = await request.body()
    if len(raw_body) > settings.proxy_max_body_bytes:
        raise HTTPException(status_code=413, detail={"code": "payload_too_large", "message": "Request body exceeds proxy size limit"})
    try:
        body = json.loads(raw_body)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail={"code": "invalid_json", "message": "Request body must be valid JSON"}) from exc
    if not isinstance(body, dict) or not isinstance(body.get("model"), str) or not body["model"].strip():
        raise HTTPException(status_code=422, detail={"code": "invalid_request", "message": "model is required"})

    upstream = validate_upstream_url(settings.proxy_upstream_url)
    headers = _upstream_headers(authorization, credentials)
    model_name = body["model"].strip()
    is_stream = bool(body.get("stream", False))
    request_id = f"proxy_{uuid.uuid4().hex}"
    started_at = datetime.now(timezone.utc)
    project_id = _resolve_project_id(db, x_tokentrack_project)

    if is_stream:
        stream_body = dict(body)
        stream_opts = dict(stream_body.get("stream_options") or {})
        stream_opts.setdefault("include_usage", True)
        stream_body["stream_options"] = stream_opts

        def _stream_gen():
            final_payload: dict[str, Any] = {}
            interrupted = False
            error_msg: str | None = None
            try:
                with httpx.Client(base_url=upstream, timeout=settings.proxy_timeout_seconds, transport=transport) as client:
                    with client.stream("POST", "/chat/completions", headers=headers, json=stream_body) as resp:
                        if resp.status_code >= 400:
                            resp.read()
                            interrupted = True
                            error_msg = f"Upstream returned HTTP {resp.status_code}"
                            raise HTTPException(status_code=resp.status_code, detail={"code": "upstream_error", "message": error_msg})
                        for _, parsed, raw_line in iter_sse_events(resp.iter_lines()):
                            if parsed is not None:
                                if "usage" in parsed and isinstance(parsed["usage"], dict):
                                    final_payload = parsed
                                if "model" in parsed and "model" not in final_payload:
                                    final_payload["model"] = parsed["model"]
                            yield raw_line + "\n"
            except httpx.HTTPError as exc:
                interrupted = True
                error_msg = f"Upstream stream error: {exc}"
                raise HTTPException(status_code=502, detail={"code": "upstream_stream_error", "message": error_msg}) from exc
            finally:
                _record_proxy_usage(
                    db,
                    payload=final_payload,
                    model_fallback=model_name,
                    stream=True,
                    started_at=started_at,
                    request_id=request_id,
                    agent=x_tokentrack_agent,
                    project_id=project_id,
                    session_id=x_tokentrack_session_id,
                    interrupted=interrupted or not bool(final_payload.get("usage")),
                    error=error_msg,
                )

        return StreamingResponse(_stream_gen(), media_type="text/event-stream")

    try:
        with httpx.Client(base_url=upstream, timeout=settings.proxy_timeout_seconds, transport=transport) as client:
            resp = client.post("/chat/completions", headers=headers, json=body)
    except httpx.TimeoutException as exc:
        _record_proxy_usage(
            db, payload={}, model_fallback=model_name, stream=False, started_at=started_at,
            request_id=request_id, agent=x_tokentrack_agent, project_id=project_id, session_id=x_tokentrack_session_id,
            interrupted=True, error="Upstream proxy timeout",
        )
        raise HTTPException(status_code=504, detail={"code": "upstream_timeout", "message": "Upstream request timed out"}) from exc
    except httpx.HTTPError as exc:
        _record_proxy_usage(
            db, payload={}, model_fallback=model_name, stream=False, started_at=started_at,
            request_id=request_id, agent=x_tokentrack_agent, project_id=project_id, session_id=x_tokentrack_session_id,
            interrupted=True, error=f"Upstream connection error: {exc}",
        )
        raise HTTPException(status_code=502, detail={"code": "upstream_unreachable", "message": f"Upstream unreachable: {exc}"}) from exc

    if resp.status_code >= 400:
        _record_proxy_usage(
            db, payload={}, model_fallback=model_name, stream=False, started_at=started_at,
            request_id=request_id, agent=x_tokentrack_agent, project_id=project_id, session_id=x_tokentrack_session_id,
            interrupted=True, error=f"Upstream returned HTTP {resp.status_code}",
        )
        raise HTTPException(status_code=resp.status_code, detail={"code": "upstream_error", "message": f"Upstream returned HTTP {resp.status_code}"})

    data = resp.json()
    _record_proxy_usage(
        db,
        payload=data if isinstance(data, dict) else {},
        model_fallback=model_name,
        stream=False,
        started_at=started_at,
        request_id=request_id,
        agent=x_tokentrack_agent,
        project_id=project_id,
        session_id=x_tokentrack_session_id,
    )
    return data
