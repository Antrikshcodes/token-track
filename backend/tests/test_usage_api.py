def payload(**changes):
    result = {"event_id": "provider-event-1", "provider": "Ollama", "model": "qwen-local", "input_tokens": 120, "output_tokens": 80, "cached_tokens": 20, "reasoning_tokens": 10, "started_at": "2026-05-01T10:00:00Z", "completed_at": "2026-05-01T10:00:01Z", "inference_duration_ms": 1000, "tracking_source": "ollama_api", "accuracy_status": "verified", "metadata": {"runtime": "local"}}
    result.update(changes)
    return result


def test_ingestion_retrieval_analytics_filtering_and_delete(client):
    created = client.post("/api/usage/events", json=payload())
    assert created.status_code == 201
    assert created.json()["total_tokens"] == 200
    assert created.json()["cached_tokens"] == 20

    listing = client.get("/api/usage/events", params={"provider": "Ollama", "limit": 1})
    assert listing.status_code == 200
    assert listing.json()["total"] == 1
    event_id = listing.json()["items"][0]["event_id"]
    assert client.get(f"/api/usage/events/{event_id}").json()["model"] == "qwen-local"

    summary = client.get("/api/analytics/overview").json()
    assert summary == {"total_tokens": 200, "input_tokens": 120, "output_tokens": 80, "event_count": 1, "session_count": 0, "inference_duration_ms": 1000, "known_token_events": 1, "unknown_token_events": 0}
    assert client.get("/api/analytics/providers").json()[0]["provider"] == "Ollama"
    assert client.get("/api/analytics/models").json()[0]["model"] == "qwen-local"
    assert client.get("/api/analytics/daily").json()[0]["total_tokens"] == 200

    deleted = client.delete(f"/api/usage/events/{event_id}")
    assert deleted.status_code == 200
    assert deleted.json()["deleted"] is True
    assert client.get("/api/usage/events").json()["total"] == 0


def test_duplicate_external_event_identifier_returns_conflict(client):
    assert client.post("/api/usage/events", json=payload()).status_code == 201
    duplicate = client.post("/api/usage/events", json=payload(output_tokens=900))
    assert duplicate.status_code == 409
    assert duplicate.json()["detail"]["code"] == "duplicate_event"
    assert client.get("/api/usage/events").json()["total"] == 1


def test_missing_provider_identifier_is_rejected_for_verified_usage(client):
    invalid = client.post("/api/usage/events", json=payload(input_tokens=None))
    assert invalid.status_code == 422


def test_page_filters_and_invalid_date_range(client):
    client.post("/api/usage/events", json=payload())
    assert client.get("/api/usage/events", params={"model": "other"}).json()["total"] == 0
    assert client.get("/api/usage/events", params={"limit": 1, "offset": 1}).json()["items"] == []
    invalid = client.get("/api/analytics/overview", params={"start_at": "2026-05-02T00:00:00Z", "end_at": "2026-05-01T00:00:00Z"})
    assert invalid.status_code == 422


def test_get_missing_event_returns_safe_error(client):
    missing = client.get("/api/usage/events/no-such-event")
    assert missing.status_code == 404
    assert missing.json()["detail"]["code"] == "event_not_found"


def test_cost_rate_is_explicit_and_applies_to_event_time(client):
    created = client.post("/api/usage/events", json=payload())
    event_id = created.json()["event_id"]
    unpriced = client.get(f"/api/costs/events/{event_id}").json()
    assert unpriced["status"] == "unpriced"
    assert unpriced["amount"] is None

    rate = client.post("/api/cost-rates", json={"provider": "Ollama", "model": "qwen-local", "input_price_per_million": "1", "output_price_per_million": "2", "cached_input_price_per_million": "0.5", "currency": "usd", "effective_from": "2026-04-01T00:00:00Z"})
    assert rate.status_code == 201
    assert rate.json()["currency"] == "USD"
    estimate = client.get(f"/api/costs/events/{event_id}").json()
    assert estimate == {"event_id": event_id, "status": "estimated", "amount": 0.00027, "currency": "USD"}
    assert client.get("/api/cost-rates").json()[0]["model"] == "qwen-local"
    summary = client.get("/api/analytics/costs").json()
    assert summary["estimated_totals"] == [{"currency": "USD", "amount": "0.00027"}]
    assert summary["providers"][0]["provider"] == "Ollama"
    assert summary["models"][0]["model"] == "qwen-local"
    assert summary["unpriced_events"] == 0


def test_unknown_token_metadata_is_counted_but_not_presented_as_zero_tokens(client):
    unknown = payload(event_id="metadata-only", accuracy_status="unavailable", input_tokens=None, output_tokens=None, total_tokens=None, cached_tokens=None, reasoning_tokens=None)
    assert client.post("/api/usage/events", json=unknown).status_code == 201
    summary = client.get("/api/analytics/overview").json()
    assert summary["event_count"] == 1
    assert summary["known_token_events"] == 0
    assert summary["unknown_token_events"] == 1
