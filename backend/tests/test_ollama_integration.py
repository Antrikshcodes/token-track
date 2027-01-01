"""Comprehensive mocked tests for TokenTrack's Phase 3 Ollama integration."""
from __future__ import annotations

import json
from datetime import datetime, timezone

import httpx
import pytest
from sqlalchemy import func, select

from tokentrack.models import Model, UsageEvent
from tokentrack.ollama.client import OllamaClient, OllamaConnectionError, OllamaTimeoutError
from tokentrack.ollama.collector import OllamaUsageCollector, map_telemetry_to_event
from tokentrack.ollama.discovery import sync_ollama_models
from tokentrack.ollama.interfaces import OllamaEndpointConfig
from tokentrack.ollama.monitor import OllamaConnectionMonitor
from tokentrack.ollama.router import get_ollama_monitor
from tokentrack.ollama.streaming import StreamingTelemetryCollector
from tokentrack.ollama.telemetry import ns_to_ms, parse_generation_telemetry
from tokentrack.main import app


def _mock_transport(handler):
    return httpx.MockTransport(handler)


def test_ollama_client_connection_success_failure_and_timeout():
    ok_client = OllamaClient(
        OllamaEndpointConfig(host="127.0.0.1", port=11434),
        transport=_mock_transport(lambda req: httpx.Response(200, json={"version": "0.6.2"})),
    )
    health = ok_client.check_health()
    assert health.status == "connected"
    assert health.reachable is True
    assert health.version == "0.6.2"

    def raise_connect(req):
        raise httpx.ConnectError("Connection refused", request=req)

    down_client = OllamaClient(transport=_mock_transport(raise_connect))
    down_health = down_client.check_health()
    assert down_health.status == "disconnected"
    assert down_health.reachable is False
    assert "not reachable" in (down_health.error or "")

    def raise_timeout(req):
        raise httpx.ReadTimeout("Timed out", request=req)

    timeout_client = OllamaClient(
        OllamaEndpointConfig(timeout_seconds=1.5),
        transport=_mock_transport(raise_timeout),
    )
    timeout_health = timeout_client.check_health()
    assert timeout_health.status == "error"
    assert timeout_health.reachable is False
    assert "Timed out" in (timeout_health.error or "")


def test_model_discovery_sync_and_removal_preserves_history(db_session):
    tags_v1 = {
        "models": [
            {
                "name": "qwen2.5:7b",
                "model": "qwen2.5:7b",
                "modified_at": "2026-05-01T12:00:00Z",
                "size": 4683075271,
                "digest": "sha256:abc123",
                "details": {
                    "format": "gguf",
                    "family": "qwen2",
                    "families": ["qwen2"],
                    "parameter_size": "7.6B",
                    "quantization_level": "Q4_K_M",
                },
            },
            {
                "name": "llama3.2:3b",
                "model": "llama3.2:3b",
                "size": 2019393189,
                "details": {"family": "llama", "parameter_size": "3.2B", "quantization_level": "Q4_K_M"},
            },
        ]
    }
    current_payload = tags_v1

    def handler(req: httpx.Request):
        if req.url.path == "/api/version":
            return httpx.Response(200, json={"version": "0.6.2"})
        if req.url.path == "/api/tags":
            return httpx.Response(200, json=current_payload)
        return httpx.Response(404)

    client = OllamaClient(transport=_mock_transport(handler))
    monitor = OllamaConnectionMonitor(client=client)

    res1 = sync_ollama_models(db_session, client, monitor=monitor)
    assert res1.status == "connected"
    assert res1.models_discovered == 2
    assert res1.models_added == 2
    assert res1.models_removed == 0

    # Sync again with same models -> no duplicates, updated instead of added
    res2 = sync_ollama_models(db_session, client, monitor=monitor)
    assert res2.models_added == 0
    assert res2.models_updated == 2
    assert db_session.scalar(select(func.count(Model.id))) == 2

    # Record a usage event for llama3.2:3b before it is removed from Ollama
    collector = OllamaUsageCollector(
        OllamaClient(
            transport=_mock_transport(
                lambda req: httpx.Response(
                    200,
                    json={
                        "model": "llama3.2:3b",
                        "done": True,
                        "prompt_eval_count": 40,
                        "eval_count": 25,
                        "total_duration": 1_500_000_000,
                    },
                )
            )
        )
    )
    collector.run_sync(db_session, endpoint_type="generate", payload={"model": "llama3.2:3b", "prompt": "hi"})
    assert db_session.scalar(select(func.count(UsageEvent.id))) == 1

    # Now remove llama3.2:3b from Ollama's /api/tags
    current_payload = {"models": [tags_v1["models"][0]]}
    res3 = sync_ollama_models(db_session, client, monitor=monitor)
    assert res3.models_discovered == 1
    assert res3.models_removed == 1

    removed_model = db_session.scalar(select(Model).where(Model.model_identifier == "llama3.2:3b"))
    assert removed_model is not None
    assert removed_model.is_installed is False
    # Historical usage event is preserved
    assert db_session.scalar(select(func.count(UsageEvent.id))) == 1


def test_telemetry_parsing_duration_conversion_and_zero_vs_missing():
    assert ns_to_ms(None) is None
    assert ns_to_ms(0) == 0
    assert ns_to_ms(1_500_000_000) == 1500
    assert ns_to_ms(2_499_999) == 2

    started = datetime(2026, 5, 1, 10, 0, 0, tzinfo=timezone.utc)
    # Zero token counts are valid actual values, NOT missing
    zero_tel = parse_generation_telemetry(
        {
            "model": "qwen2.5:7b",
            "done": True,
            "prompt_eval_count": 0,
            "eval_count": 0,
            "total_duration": 500_000_000,
            "load_duration": 100_000_000,
            "prompt_eval_duration": 150_000_000,
            "eval_duration": 250_000_000,
        },
        model_fallback="qwen2.5:7b",
        endpoint_type="generate",
        stream=False,
        started_at=started,
    )
    assert zero_tel.input_tokens == 0
    assert zero_tel.output_tokens == 0
    assert zero_tel.total_tokens == 0
    assert zero_tel.inference_duration_ms == 500
    assert zero_tel.partial_telemetry is False
    event_zero = map_telemetry_to_event(zero_tel)
    assert event_zero.accuracy_status == "verified"

    # Missing token counts -> never fabricated, marked unavailable
    missing_tel = parse_generation_telemetry(
        {"model": "qwen2.5:7b", "done": True, "total_duration": 200_000_000},
        model_fallback="qwen2.5:7b",
        endpoint_type="chat",
        stream=False,
        started_at=started,
    )
    assert missing_tel.input_tokens is None
    assert missing_tel.output_tokens is None
    assert missing_tel.total_tokens is None
    assert missing_tel.partial_telemetry is True
    assert "prompt_eval_count" in missing_tel.missing_fields
    event_missing = map_telemetry_to_event(missing_tel)
    assert event_missing.accuracy_status == "unavailable"


def test_streaming_telemetry_completed_interrupted_and_malformed(db_session):
    chunks = [
        json.dumps({"model": "qwen2.5:7b", "response": "Hello", "done": False}),
        json.dumps({"model": "qwen2.5:7b", "response": " world", "done": False}),
        json.dumps(
            {
                "model": "qwen2.5:7b",
                "response": "",
                "done": True,
                "done_reason": "stop",
                "prompt_eval_count": 18,
                "eval_count": 12,
                "total_duration": 900_000_000,
                "eval_duration": 600_000_000,
            }
        ),
    ]
    stream_body = "\n".join(chunks) + "\n"
    client = OllamaClient(
        transport=_mock_transport(lambda req: httpx.Response(200, content=stream_body.encode()))
    )
    collector = OllamaUsageCollector(client)
    lines = list(
        collector.run_stream(
            db_session,
            endpoint_type="chat",
            payload={"model": "qwen2.5:7b", "messages": [{"role": "user", "content": "hi"}]},
            request_id="req-stream-1",
        )
    )
    assert len(lines) == 3
    # Exactly ONE usage event created for the 3 chunks
    events = db_session.scalars(select(UsageEvent)).all()
    assert len(events) == 1
    assert events[0].input_tokens == 18
    assert events[0].output_tokens == 12
    assert events[0].total_tokens == 30
    assert events[0].inference_duration_ms == 900
    assert events[0].accuracy_status == "verified"
    assert events[0].event_metadata["stream"] is True

    # Interrupted + malformed stream test
    sc = StreamingTelemetryCollector(model_fallback="qwen2.5:7b", endpoint_type="generate")
    sc.process_line("{bad json")
    sc.process_line(json.dumps({"model": "qwen2.5:7b", "response": "partial", "done": False}))
    interrupted_tel = sc.finalize()
    assert interrupted_tel.interrupted is True
    assert interrupted_tel.partial_telemetry is True
    assert interrupted_tel.input_tokens is None
    assert "malformed" in (interrupted_tel.error or "")


def test_failed_generation_and_event_deduplication(db_session):
    def fail_handler(req):
        raise httpx.ReadTimeout("timeout", request=req)

    failing_collector = OllamaUsageCollector(OllamaClient(transport=_mock_transport(fail_handler)))
    with pytest.raises(OllamaTimeoutError):
        failing_collector.run_sync(
            db_session,
            endpoint_type="generate",
            payload={"model": "qwen2.5:7b", "prompt": "hi"},
            request_id="req-fail-1",
        )
    failed_events = db_session.scalars(select(UsageEvent)).all()
    assert len(failed_events) == 1
    assert failed_events[0].accuracy_status == "unavailable"
    assert failed_events[0].event_metadata["interrupted"] is True

    # Replay with same request_id must deduplicate
    ok_collector = OllamaUsageCollector(
        OllamaClient(
            transport=_mock_transport(
                lambda req: httpx.Response(
                    200,
                    json={"model": "qwen2.5:7b", "done": True, "prompt_eval_count": 10, "eval_count": 5},
                )
            )
        )
    )
    _, _, created_first = ok_collector.run_sync(
        db_session,
        endpoint_type="generate",
        payload={"model": "qwen2.5:7b", "prompt": "hi"},
        request_id="req-dedupe-1",
    )
    _, _, created_second = ok_collector.run_sync(
        db_session,
        endpoint_type="generate",
        payload={"model": "qwen2.5:7b", "prompt": "hi"},
        request_id="req-dedupe-1",
    )
    assert created_first is True
    assert created_second is False


def test_background_monitor_lifecycle_and_recovery(db_session, monkeypatch):
    state = {"up": False}

    def handler(req: httpx.Request):
        if not state["up"]:
            raise httpx.ConnectError("down", request=req)
        if req.url.path == "/api/version":
            return httpx.Response(200, json={"version": "0.6.2"})
        return httpx.Response(200, json={"models": []})

    recovered_calls = []
    client = OllamaClient(transport=_mock_transport(handler))
    monitor = OllamaConnectionMonitor(
        client=client,
        health_cache_seconds=60.0,
        poll_interval_seconds=0.05,
        on_recover=lambda db, c: recovered_calls.append(c.endpoint),
    )

    h1, rec1 = monitor.check_health(force=True, db=db_session)
    assert h1.status == "disconnected"
    assert rec1 is False

    # Cached result avoids redundant polling
    state["up"] = True
    h2, _ = monitor.check_health(force=False, db=db_session)
    assert h2.status == "disconnected"

    # Force check detects recovery
    h3, rec3 = monitor.check_health(force=True, db=db_session)
    assert h3.status == "connected"
    assert rec3 is True

    # Start & stop background thread cleanly
    monitor.start()
    monitor.stop(timeout=1.0)
    assert monitor._thread is None


def test_ollama_api_endpoints(client):
    def handler(req: httpx.Request):
        if req.url.path == "/api/version":
            return httpx.Response(200, json={"version": "0.6.5"})
        if req.url.path == "/api/tags":
            return httpx.Response(
                200,
                json={
                    "models": [
                        {
                            "name": "qwen2.5:7b",
                            "model": "qwen2.5:7b",
                            "size": 123456,
                            "details": {"family": "qwen2", "parameter_size": "7.6B", "quantization_level": "Q4_K_M"},
                        }
                    ]
                },
            )
        if req.url.path == "/api/generate":
            return httpx.Response(
                200,
                json={
                    "model": "qwen2.5:7b",
                    "response": "42",
                    "done": True,
                    "prompt_eval_count": 15,
                    "eval_count": 8,
                    "total_duration": 800_000_000,
                },
            )
        return httpx.Response(404)

    mock_monitor = OllamaConnectionMonitor(client=OllamaClient(transport=_mock_transport(handler)))
    app.dependency_overrides[get_ollama_monitor] = lambda: mock_monitor
    try:
        status_res = client.get("/api/ollama/status?refresh=true")
        assert status_res.status_code == 200
        assert status_res.json()["status"] == "connected"
        assert status_res.json()["installed_model_count"] == 1

        test_res = client.post("/api/ollama/test")
        assert test_res.status_code == 200
        assert test_res.json()["reachable"] is True

        sync_res = client.post("/api/ollama/sync")
        assert sync_res.status_code == 200
        assert sync_res.json()["models_discovered"] == 1

        models_res = client.get("/api/ollama/models")
        assert models_res.status_code == 200
        assert len(models_res.json()) == 1
        assert models_res.json()[0]["family"] == "qwen2"

        gen_res = client.post("/api/ollama/generate", json={"model": "qwen2.5:7b", "prompt": "What is 6*7?"})
        assert gen_res.status_code == 200
        assert gen_res.json()["response"] == "42"

        usage_res = client.get("/api/ollama/usage")
        assert usage_res.status_code == 200
        usage_body = usage_res.json()
        assert usage_body["overview"]["total_input_tokens"] == 15
        assert usage_body["overview"]["total_output_tokens"] == 8
        assert usage_body["overview"]["total_tokens"] == 23
        assert usage_body["overview"]["total_requests"] == 1

        activity_res = client.get("/api/ollama/activity")
        assert activity_res.status_code == 200
        act_body = activity_res.json()
        assert act_body["total"] == 1
        assert act_body["items"][0]["model"] == "qwen2.5:7b"
        assert act_body["items"][0]["accuracy_status"] == "verified"
    finally:
        app.dependency_overrides.pop(get_ollama_monitor, None)
