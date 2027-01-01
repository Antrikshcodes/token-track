"""Mocked tests for Phase 4 multi-provider cloud AI integrations."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from decimal import Decimal

import httpx
import pytest
from sqlalchemy import func, select

from tokentrack.integrations.anthropic.adapter import AnthropicAdapter
from tokentrack.integrations.anthropic.normalizer import normalize_anthropic_usage
from tokentrack.integrations.base import ProviderAuthError
from tokentrack.integrations.collector import UnifiedUsageCollector
from tokentrack.integrations.credentials import CredentialManager, mask_secret
from tokentrack.integrations.gemini.adapter import GeminiAdapter
from tokentrack.integrations.gemini.normalizer import normalize_gemini_usage
from tokentrack.integrations.openai.adapter import OpenAIAdapter
from tokentrack.integrations.openai.normalizer import normalize_openai_usage
from tokentrack.integrations.registry import ProviderRegistry
from tokentrack.integrations.router import get_credential_manager, get_provider_registry
from tokentrack.main import app
from tokentrack.models import CostRate, Model, Provider, UsageEvent


def _mock(handler):
    return httpx.MockTransport(handler)


def test_credential_masking_and_local_store_security(tmp_path):
    store = tmp_path / "creds.json"
    cm = CredentialManager(store_path=store)

    assert cm.get_status("openai").configured is False
    assert mask_secret("sk-proj-1234567890abcdef") == "sk-p••••••••cdef"

    status = cm.set_credential("openai", "sk-proj-secret-key-9876")
    assert status.configured is True
    assert status.source == "local_store"
    assert status.masked_key == "sk-p••••••••9876"
    assert "secret-key" not in (status.masked_key or "")
    assert (store.stat().st_mode & 0o777) == 0o600

    cleared = cm.clear_credential("openai")
    assert cleared.configured is False
    assert cleared.masked_key is None


def test_openai_normalization_and_streaming(db_session, tmp_path):
    started = datetime(2026, 6, 1, 10, 0, 0, tzinfo=timezone.utc)
    # Chat completions + cached + reasoning
    tel = normalize_openai_usage(
        {
            "id": "chatcmpl-123",
            "model": "gpt-4o",
            "usage": {
                "prompt_tokens": 100,
                "completion_tokens": 50,
                "total_tokens": 150,
                "prompt_tokens_details": {"cached_tokens": 40},
                "completion_tokens_details": {"reasoning_tokens": 10},
            },
        },
        model_fallback="gpt-4o",
        endpoint="/chat/completions",
        stream=False,
        started_at=started,
    )
    assert tel.input_tokens == 100
    assert tel.output_tokens == 50
    assert tel.cached_tokens == 40
    assert tel.reasoning_tokens == 10
    assert tel.total_tokens == 150
    assert tel.partial_telemetry is False

    # Responses API format
    resp_tel = normalize_openai_usage(
        {
            "id": "resp-456",
            "model": "gpt-4.1",
            "usage": {"input_tokens": 80, "output_tokens": 20, "total_tokens": 100},
        },
        model_fallback="gpt-4.1",
        endpoint="/responses",
        stream=False,
        started_at=started,
    )
    assert resp_tel.input_tokens == 80
    assert resp_tel.output_tokens == 20

    # Streaming SSE
    sse_lines = [
        'data: {"id":"chatcmpl-s1","model":"gpt-4o","choices":[{"delta":{"content":"Hi"}}]}\n',
        'data: {"id":"chatcmpl-s1","model":"gpt-4o","usage":{"prompt_tokens":20,"completion_tokens":10,"total_tokens":30}}\n',
        "data: [DONE]\n",
    ]
    adapter = OpenAIAdapter(transport=_mock(lambda req: httpx.Response(200, content="".join(sse_lines).encode())))
    cm = CredentialManager(store_path=tmp_path / "creds.json")
    cm.set_credential("openai", "sk-test-openai-key")
    collector = UnifiedUsageCollector(cm)
    chunks = list(
        collector.run_stream(
            db_session,
            adapter,
            model="gpt-4o",
            payload={"messages": [{"role": "user", "content": "hi"}]},
            request_id="openai-stream-1",
        )
    )
    assert len(chunks) == 3
    events = db_session.scalars(select(UsageEvent)).all()
    assert len(events) == 1
    assert events[0].total_tokens == 30
    assert events[0].accuracy_status == "verified"


def test_anthropic_normalization_and_streaming(db_session, tmp_path):
    started = datetime(2026, 6, 1, 10, 0, 0, tzinfo=timezone.utc)
    tel = normalize_anthropic_usage(
        {
            "id": "msg_123",
            "model": "claude-sonnet-4-20250514",
            "usage": {
                "input_tokens": 120,
                "output_tokens": 60,
                "cache_creation_input_tokens": 30,
                "cache_read_input_tokens": 50,
            },
        },
        model_fallback="claude-sonnet-4-20250514",
        endpoint="/messages",
        stream=False,
        started_at=started,
    )
    assert tel.input_tokens == 120
    assert tel.output_tokens == 60
    assert tel.cached_tokens == 50
    assert tel.total_tokens == 180
    assert tel.provider_metadata["anthropic"]["cache_creation_input_tokens"] == 30

    sse_body = (
        "event: message_start\n"
        'data: {"type":"message_start","message":{"id":"msg_s1","model":"claude-sonnet-4-20250514","usage":{"input_tokens":25,"output_tokens":1}}}\n\n'
        "event: message_delta\n"
        'data: {"type":"message_delta","usage":{"output_tokens":15}}\n\n'
    )
    adapter = AnthropicAdapter(transport=_mock(lambda req: httpx.Response(200, content=sse_body.encode())))
    cm = CredentialManager(store_path=tmp_path / "creds.json")
    cm.set_credential("anthropic", "sk-ant-test-key")
    collector = UnifiedUsageCollector(cm)
    list(collector.run_stream(db_session, adapter, model="claude-sonnet-4-20250514", payload={"messages": []}, request_id="ant-1"))
    event = db_session.scalar(select(UsageEvent).where(UsageEvent.external_event_id == "ant-1"))
    assert event is not None
    assert event.input_tokens == 25
    assert event.output_tokens == 15
    assert event.total_tokens == 40


def test_gemini_normalization_and_streaming(db_session, tmp_path):
    started = datetime(2026, 6, 1, 10, 0, 0, tzinfo=timezone.utc)
    tel = normalize_gemini_usage(
        {
            "responseId": "gem-1",
            "modelVersion": "gemini-2.5-flash",
            "usageMetadata": {
                "promptTokenCount": 90,
                "candidatesTokenCount": 45,
                "cachedContentTokenCount": 20,
                "thoughtsTokenCount": 12,
                "totalTokenCount": 135,
            },
        },
        model_fallback="gemini-2.5-flash",
        endpoint="/models/gemini-2.5-flash:generateContent",
        stream=False,
        started_at=started,
    )
    assert tel.input_tokens == 90
    assert tel.output_tokens == 45
    assert tel.cached_tokens == 20
    assert tel.reasoning_tokens == 12
    assert tel.total_tokens == 135

    sse_body = (
        'data: {"modelVersion":"gemini-2.5-flash","candidates":[]}\n\n'
        'data: {"modelVersion":"gemini-2.5-flash","usageMetadata":{"promptTokenCount":14,"candidatesTokenCount":6,"totalTokenCount":20}}\n\n'
    )
    adapter = GeminiAdapter(transport=_mock(lambda req: httpx.Response(200, content=sse_body.encode())))
    cm = CredentialManager(store_path=tmp_path / "creds.json")
    cm.set_credential("gemini", "AIza-test-gemini-key")
    collector = UnifiedUsageCollector(cm)
    list(collector.run_stream(db_session, adapter, model="gemini-2.5-flash", payload={"contents": []}, request_id="gem-s1"))
    event = db_session.scalar(select(UsageEvent).where(UsageEvent.external_event_id == "gem-s1"))
    assert event is not None
    assert event.total_tokens == 20


def test_missing_telemetry_and_auth_failure_handling(db_session, tmp_path):
    cm = CredentialManager(store_path=tmp_path / "creds.json")
    adapter = OpenAIAdapter(transport=_mock(lambda req: httpx.Response(401, json={"error": {"message": "Invalid API key"}})))
    collector = UnifiedUsageCollector(cm)

    with pytest.raises(ProviderAuthError):
        collector.run_sync(db_session, adapter, model="gpt-4o", payload={"messages": []}, request_id="auth-fail-1")

    ev = db_session.scalar(select(UsageEvent).where(UsageEvent.external_event_id == "auth-fail-1"))
    assert ev is not None
    assert ev.accuracy_status == "unavailable"
    assert ev.input_tokens is None


def test_provider_api_endpoints_and_unified_analytics(client, db_session, tmp_path):
    cm = CredentialManager(store_path=tmp_path / "creds.json")
    reg = ProviderRegistry()
    reg.register(
        OpenAIAdapter(
            transport=_mock(
                lambda req: httpx.Response(200, json={"data": [{"id": "gpt-4o", "owned_by": "openai"}]})
                if req.url.path.endswith("/models")
                else httpx.Response(
                    200,
                    json={
                        "id": "cmpl-1",
                        "model": "gpt-4o",
                        "usage": {"prompt_tokens": 200, "completion_tokens": 100, "total_tokens": 300},
                    },
                )
            )
        )
    )
    reg.register(
        AnthropicAdapter(
            transport=_mock(
                lambda req: httpx.Response(200, json={"data": [{"id": "claude-sonnet-4-20250514", "display_name": "Claude Sonnet 4"}]})
                if req.url.path.endswith("/models")
                else httpx.Response(
                    200,
                    json={"id": "msg-1", "model": "claude-sonnet-4-20250514", "usage": {"input_tokens": 50, "output_tokens": 50}},
                )
            )
        )
    )
    reg.register(GeminiAdapter(transport=_mock(lambda req: httpx.Response(200, json={"models": []}))))

    app.dependency_overrides[get_provider_registry] = lambda: reg
    app.dependency_overrides[get_credential_manager] = lambda: cm
    try:
        # Configure OpenAI key -> response must NEVER contain raw secret
        cfg_res = client.post("/api/providers/openai/configure", json={"api_key": "sk-secret-openai-9999"})
        assert cfg_res.status_code == 200
        cfg_body = cfg_res.json()
        assert cfg_body["configured"] is True
        assert "sk-secret-openai-9999" not in json.dumps(cfg_body)
        assert cfg_body["masked_key"] == "sk-s••••••••9999"

        # List providers also masks credentials
        list_res = client.get("/api/providers")
        assert list_res.status_code == 200
        assert "sk-secret-openai-9999" not in list_res.text

        # Test connection & sync models
        test_res = client.post("/api/providers/openai/test")
        assert test_res.status_code == 200
        assert test_res.json()["reachable"] is True

        sync_res = client.post("/api/providers/openai/sync")
        assert sync_res.status_code == 200
        assert sync_res.json()["models_discovered"] == 1

        # Invoke OpenAI & Anthropic (deduped on replay)
        inv1 = client.post(
            "/api/providers/openai/invoke",
            json={"model": "gpt-4o", "payload": {"messages": [{"role": "user", "content": "hi"}]}, "request_id": "req-u1"},
        )
        assert inv1.status_code == 200
        assert inv1.json()["recorded"] is True

        inv1_replay = client.post(
            "/api/providers/openai/invoke",
            json={"model": "gpt-4o", "payload": {"messages": [{"role": "user", "content": "hi"}]}, "request_id": "req-u1"},
        )
        assert inv1_replay.status_code == 200
        assert inv1_replay.json()["recorded"] is False

        client.post("/api/providers/anthropic/configure", json={"api_key": "sk-ant-secret-1234"})
        inv2 = client.post(
            "/api/providers/anthropic/invoke",
            json={"model": "claude-sonnet-4-20250514", "payload": {"messages": [{"role": "user", "content": "hi"}]}, "request_id": "req-u2"},
        )
        assert inv2.status_code == 200

        # Add explicit cost rate for OpenAI
        openai_prov = db_session.scalar(select(Provider).where(Provider.name == "OpenAI"))
        db_session.add(
            CostRate(
                provider_id=openai_prov.id,
                model_id=None,
                input_price_per_million=Decimal("2.50"),
                output_price_per_million=Decimal("10.00"),
                currency="USD",
                effective_from=datetime(2025, 1, 1, tzinfo=timezone.utc),
            )
        )
        db_session.commit()

        unified_res = client.get("/api/analytics/unified")
        assert unified_res.status_code == 200
        u = unified_res.json()
        assert u["overview"]["total_tokens"] == 400
        assert u["overview"]["total_requests"] == 2
        assert u["overview"]["active_providers"] == 2
        assert len(u["providers"]) == 2
        assert u["costs"]["unpriced_events"] == 1  # Anthropic has no rate
        assert u["costs"]["estimated_totals"] == [{"currency": "USD", "amount": "0.0015"}]
    finally:
        app.dependency_overrides.pop(get_provider_registry, None)
        app.dependency_overrides.pop(get_credential_manager, None)
