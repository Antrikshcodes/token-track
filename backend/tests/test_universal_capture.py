"""Tests for Phase 6 CLI, OpenAI-compatible proxy, imports, and integration registry."""
from __future__ import annotations

import json

import httpx
from sqlalchemy import select

from tokentrack.cli import CliClient, main as cli_main
from tokentrack.config import settings
from tokentrack.main import app
from tokentrack.models import UsageEvent
from tokentrack.proxy.router import get_proxy_transport


def test_cli_commands_and_error_handling(capsys, tmp_path):
    def handler(req: httpx.Request):
        if req.url.path == "/api/health":
            return httpx.Response(200, json={"status": "ok", "database_ready": True})
        if req.url.path == "/api/ollama/status":
            return httpx.Response(200, json={"status": "connected", "endpoint": "http://127.0.0.1:11434", "installed_model_count": 2, "reachable": True})
        if req.url.path == "/api/analytics/overview":
            return httpx.Response(200, json={"event_count": 3, "total_tokens": 900, "input_tokens": 600, "output_tokens": 300, "session_count": 1})
        if req.url.path == "/api/providers":
            return httpx.Response(200, json=[{"provider_id": "openai", "display_name": "OpenAI", "status": "connected", "configured": True, "masked_key": "sk-p••••••••1234", "total_tokens": 500}])
        if req.url.path == "/api/agents":
            return httpx.Response(200, json=[])
        if req.url.path == "/api/projects":
            return httpx.Response(200, json=[])
        if req.url.path == "/api/sessions":
            return httpx.Response(200, json={"items": [], "total": 0})
        if req.url.path == "/api/imports/preview":
            return httpx.Response(200, json={"valid_count": 1, "invalid_count": 0, "duplicate_count": 0})
        return httpx.Response(404)

    cli_client = CliClient("http://127.0.0.1:8000", transport=httpx.MockTransport(handler))
    assert cli_main(["status"], client=cli_client) == 0
    assert "Ollama:" in capsys.readouterr().out

    assert cli_main(["--json", "doctor"], client=cli_client) == 0
    doc = json.loads(capsys.readouterr().out)
    assert doc["ok"] is True

    assert cli_main(["usage"], client=cli_client) == 0
    assert "900" in capsys.readouterr().out

    assert cli_main(["providers"], client=cli_client) == 0
    assert "sk-p••••••••1234" in capsys.readouterr().out

    sample_file = tmp_path / "sample.jsonl"
    sample_file.write_text('{"provider":"OpenAI","model":"gpt-4o","input_tokens":10,"output_tokens":5,"started_at":"2026-06-01T10:00:00Z"}\n')
    assert cli_main(["import", str(sample_file), "--preview"], client=cli_client) == 0
    assert "Valid:      1" in capsys.readouterr().out

    # Connection error
    def down(req):
        raise httpx.ConnectError("down", request=req)

    down_client = CliClient("http://127.0.0.1:8000", transport=httpx.MockTransport(down))
    assert cli_main(["status"], client=down_client) == 1
    assert "Could not connect" in capsys.readouterr().err


def test_proxy_forwarding_streaming_and_security(client, db_session, monkeypatch):
    def upstream_handler(req: httpx.Request):
        if req.url.path.endswith("/chat/completions"):
            body = json.loads(req.content)
            if body.get("stream"):
                sse = (
                    'data: {"id":"chatcmpl-p1","model":"gpt-4o","choices":[{"delta":{"content":"hi"}}]}\n\n'
                    'data: {"id":"chatcmpl-p1","model":"gpt-4o","usage":{"prompt_tokens":30,"completion_tokens":12,"total_tokens":42}}\n\n'
                    "data: [DONE]\n\n"
                )
                return httpx.Response(200, content=sse.encode(), headers={"content-type": "text/event-stream"})
            return httpx.Response(
                200,
                json={
                    "id": "chatcmpl-p0",
                    "model": "gpt-4o",
                    "choices": [{"message": {"role": "assistant", "content": "hello"}}],
                    "usage": {"prompt_tokens": 50, "completion_tokens": 25, "total_tokens": 75},
                },
            )
        return httpx.Response(404)

    app.dependency_overrides[get_proxy_transport] = lambda: httpx.MockTransport(upstream_handler)
    try:
        # Missing Authorization without stored key -> 401
        no_auth = client.post("/v1/chat/completions", json={"model": "gpt-4o", "messages": [{"role": "user", "content": "hi"}]})
        assert no_auth.status_code == 401

        # Sync proxy call with attribution headers
        sync_res = client.post(
            "/v1/chat/completions",
            headers={"Authorization": "Bearer sk-test-key", "X-TokenTrack-Agent": "proxy-agent"},
            json={"model": "gpt-4o", "messages": [{"role": "user", "content": "hi"}]},
        )
        assert sync_res.status_code == 200
        assert sync_res.json()["usage"]["total_tokens"] == 75

        # Streaming proxy call
        stream_res = client.post(
            "/v1/chat/completions",
            headers={"Authorization": "Bearer sk-test-key"},
            json={"model": "gpt-4o", "stream": True, "messages": [{"role": "user", "content": "hi"}]},
        )
        assert stream_res.status_code == 200
        assert "chatcmpl-p1" in stream_res.text

        events = db_session.scalars(select(UsageEvent).where(UsageEvent.tracking_source == "openai_proxy")).all()
        assert len(events) == 2
        assert {e.total_tokens for e in events} == {75, 42}

        # SSRF / disallowed upstream host blocked
        monkeypatch.setattr(settings, "proxy_upstream_url", "http://169.254.169.254/latest")
        ssrf_res = client.post(
            "/v1/chat/completions",
            headers={"Authorization": "Bearer sk-test-key"},
            json={"model": "gpt-4o", "messages": []},
        )
        assert ssrf_res.status_code == 403
    finally:
        app.dependency_overrides.pop(get_proxy_transport, None)


def test_imports_preview_commit_dedupe_and_integrations(client, db_session):
    jsonl_content = "\n".join([
        json.dumps({"provider": "OpenAI", "model": "gpt-4o", "input_tokens": 100, "output_tokens": 50, "started_at": "2026-06-01T10:00:00Z"}),
        json.dumps({"provider": "OpenAI", "model": "gpt-4o", "input_tokens": 100, "output_tokens": 50, "started_at": "2026-06-01T10:00:00Z"}),  # dup
        json.dumps({"provider": "", "model": "gpt-4o", "input_tokens": 10, "output_tokens": 5, "started_at": "2026-06-01T10:00:00Z"}),  # invalid
    ])
    prev = client.post("/api/imports/preview", json={"format": "jsonl", "content": jsonl_content, "source_name": "test.jsonl"})
    assert prev.status_code == 200
    assert prev.json()["valid_count"] == 1
    assert prev.json()["duplicate_count"] == 1
    assert prev.json()["invalid_count"] == 1

    comm = client.post("/api/imports/commit", json={"format": "jsonl", "content": jsonl_content, "source_name": "test.jsonl"})
    assert comm.status_code == 200
    assert comm.json()["imported_count"] == 1

    # CSV import
    csv_content = "provider,model,input_tokens,output_tokens,started_at\nAnthropic,claude-sonnet-4,200,80,2026-06-02T11:00:00Z\n"
    csv_res = client.post("/api/imports/commit", json={"format": "csv", "content": csv_content, "source_name": "usage.csv"})
    assert csv_res.status_code == 200
    assert csv_res.json()["imported_count"] == 1

    # Imported events must be labeled 'imported', never 'verified'
    imported = db_session.scalars(select(UsageEvent).where(UsageEvent.accuracy_status == "imported")).all()
    assert len(imported) == 2

    # Batch API
    batch_res = client.post(
        "/api/usage/events/batch",
        json={
            "events": [
                {
                    "event_id": "sdk-b1",
                    "provider": "OpenAI",
                    "model": "gpt-4.1",
                    "input_tokens": 50,
                    "output_tokens": 25,
                    "started_at": "2026-06-03T10:00:00Z",
                    "tracking_source": "python_sdk",
                    "accuracy_status": "verified",
                }
            ]
        },
    )
    assert batch_res.status_code == 200
    assert batch_res.json()["inserted"] == 1

    # Integration registry & import history
    ints = client.get("/api/integrations").json()
    by_id = {i["id"]: i for i in ints}
    assert by_id["python_sdk"]["events_collected"] == 1
    assert by_id["file_import"]["events_collected"] == 2
    assert len(client.get("/api/imports/history").json()) == 2
