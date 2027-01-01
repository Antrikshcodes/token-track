"""Tests for the TokenTrack Python SDK."""
from __future__ import annotations

import json
import httpx
import pytest

from tokentrack_sdk import (
    TokenTrack,
    TokenTrackDuplicateError,
    TokenTrackUnavailableError,
    TokenTrackValidationError,
    UsageRecord,
)


def test_sdk_record_usage_and_project_resolution():
    seen = []

    def handler(req: httpx.Request):
        if req.method == "GET" and req.url.path == "/api/projects":
            return httpx.Response(200, json=[{"id": 7, "name": "my-project"}])
        if req.method == "POST" and req.url.path == "/api/usage/events":
            body = json.loads(req.content)
            seen.append(body)
            return httpx.Response(201, json={"id": 1, **body})
        return httpx.Response(404)

    tracker = TokenTrack("http://127.0.0.1:8000", transport=httpx.MockTransport(handler))
    res = tracker.record_usage(
        provider="openai",
        model="gpt-4.1",
        input_tokens=1200,
        output_tokens=450,
        agent="coding-agent",
        project="my-project",
        cost_usd=0.012,
    )
    assert res["project_id"] == 7
    assert seen[0]["agent"] == "coding-agent"
    assert seen[0]["metadata"]["cost_usd"] == 0.012


def test_sdk_retry_and_unavailable_error():
    attempts = {"count": 0}

    def flaky_handler(req: httpx.Request):
        attempts["count"] += 1
        if attempts["count"] == 1:
            return httpx.Response(503, text="busy")
        return httpx.Response(201, json={"id": 2})

    tracker = TokenTrack(
        "http://127.0.0.1:8000",
        max_retries=2,
        retry_backoff_seconds=0.0,
        transport=httpx.MockTransport(flaky_handler),
    )
    res = tracker.record_usage(provider="openai", model="gpt-4o", input_tokens=10, output_tokens=5)
    assert res["id"] == 2
    assert attempts["count"] == 2

    def down_handler(req: httpx.Request):
        raise httpx.ConnectError("refused", request=req)

    down_tracker = TokenTrack(
        "http://127.0.0.1:8000",
        max_retries=1,
        retry_backoff_seconds=0.0,
        transport=httpx.MockTransport(down_handler),
    )
    with pytest.raises(TokenTrackUnavailableError):
        down_tracker.record_usage(provider="openai", model="gpt-4o", input_tokens=10, output_tokens=5)


def test_sdk_validation_duplicate_and_batch():
    def handler(req: httpx.Request):
        if req.url.path == "/api/usage/events":
            return httpx.Response(409, json={"detail": {"code": "duplicate_event", "event_id": "ev-1"}})
        if req.url.path == "/api/usage/events/batch":
            body = json.loads(req.content)
            return httpx.Response(200, json={"inserted": len(body["events"]), "duplicates": 0, "errors": []})
        return httpx.Response(404)

    tracker = TokenTrack("http://127.0.0.1:8000", transport=httpx.MockTransport(handler))
    with pytest.raises(TokenTrackValidationError):
        tracker.record_usage(provider="openai", model="gpt-4o", input_tokens=None, output_tokens=5)

    with pytest.raises(TokenTrackDuplicateError):
        tracker.record_usage(provider="openai", model="gpt-4o", input_tokens=10, output_tokens=5, event_id="ev-1")

    batch_res = tracker.record_batch([
        UsageRecord(provider="openai", model="gpt-4o", input_tokens=10, output_tokens=5),
        UsageRecord(provider="anthropic", model="claude-sonnet-4", input_tokens=20, output_tokens=10),
    ])
    assert batch_res["inserted"] == 2
