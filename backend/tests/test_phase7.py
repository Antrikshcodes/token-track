"""Tests for Phase 7 advanced analytics, budgets, alerts, exports, and settings."""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone
from decimal import Decimal

from tokentrack.models import CostRate, IntegrationState, Provider
from tokentrack.phase7.advanced_analytics import resolve_preset_range
from tokentrack.schemas import UsageEventCreate
from tokentrack.services import ingest_event


def test_advanced_analytics_and_preset_ranges(client, db_session):
    now = datetime(2026, 6, 15, 12, 0, 0, tzinfo=timezone.utc)
    s, e = resolve_preset_range("today", now=now)
    assert s == datetime(2026, 6, 15, 0, 0, 0, tzinfo=timezone.utc)
    assert e == datetime(2026, 6, 15, 23, 59, 59, 999999, tzinfo=timezone.utc)

    # Verified + imported events
    ingest_event(
        db_session,
        UsageEventCreate(
            event_id="p7-1",
            provider="OpenAI",
            model="gpt-4o",
            input_tokens=1000,
            output_tokens=500,
            started_at=datetime.now(timezone.utc) - timedelta(hours=1),
            tracking_source="openai_api",
            accuracy_status="verified",
        ),
    )
    ingest_event(
        db_session,
        UsageEventCreate(
            event_id="p7-2",
            provider="OpenAI",
            model="gpt-4o",
            input_tokens=500,
            output_tokens=500,
            started_at=datetime.now(timezone.utc) - timedelta(hours=2),
            tracking_source="import_jsonl",
            accuracy_status="imported",
        ),
    )
    prov = db_session.query(Provider).filter(Provider.name == "OpenAI").one()
    db_session.add(
        CostRate(
            provider_id=prov.id,
            model_id=None,
            input_price_per_million=Decimal("2.00"),
            output_price_per_million=Decimal("4.00"),
            currency="USD",
            effective_from=datetime(2025, 1, 1, tzinfo=timezone.utc),
        )
    )
    db_session.commit()

    res = client.get("/api/analytics/advanced?preset=7d")
    assert res.status_code == 200
    body = res.json()
    assert body["summary"]["total_tokens"] == 2500
    assert body["summary"]["verified_costs"] == [{"currency": "USD", "amount": "0.004"}]
    assert body["summary"]["estimated_costs"] == [{"currency": "USD", "amount": "0.003"}]
    assert body["summary"]["pricing_coverage_pct"] == 100.0
    assert len(body["highest_cost_models"]) == 1


def test_budgets_alerts_deduplication_and_notifications(client, db_session):
    ingest_event(
        db_session,
        UsageEventCreate(
            event_id="b-ev-1",
            provider="Anthropic",
            model="claude-sonnet-4",
            input_tokens=1_000_000,
            output_tokens=500_000,
            started_at=datetime.now(timezone.utc),
            tracking_source="anthropic_api",
            accuracy_status="verified",
        ),
    )
    prov = db_session.query(Provider).filter(Provider.name == "Anthropic").one()
    db_session.add(
        CostRate(
            provider_id=prov.id,
            model_id=None,
            input_price_per_million=Decimal("3.00"),
            output_price_per_million=Decimal("10.00"),
            currency="USD",
            effective_from=datetime(2025, 1, 1, tzinfo=timezone.utc),
        )
    )
    # Also add a provider error state
    db_session.add(
        IntegrationState(
            provider_name="Ollama",
            endpoint="http://127.0.0.1:11434",
            status="error",
            last_error="Connection refused",
        )
    )
    db_session.commit()

    # Spending = 3 + 5 = 8.00 USD; budget = 10.00 USD -> 80% consumed (triggers 50% and 75%)
    b_res = client.post(
        "/api/budgets",
        json={"name": "Monthly Anthropic", "amount": "10.00", "currency": "USD", "period": "monthly"},
    )
    assert b_res.status_code == 201
    b = b_res.json()
    assert b["current_spending"] == "8"
    assert b["remaining_budget"] == "2"
    assert b["percentage_consumed"] == 80.0

    # Evaluate alerts twice -> deduplicated!
    eval1 = client.post("/api/notifications/evaluate").json()
    assert eval1["created_count"] >= 3  # 50%, 75%, provider_err
    eval2 = client.post("/api/notifications/evaluate").json()
    assert eval2["created_count"] == 0

    notifs = client.get("/api/notifications?evaluate=false").json()
    assert notifs["unread_count"] >= 3
    first_id = notifs["items"][0]["id"]

    # Mark read & dismiss
    read_res = client.patch(f"/api/notifications/{first_id}", json={"is_read": True})
    assert read_res.status_code == 200
    assert read_res.json()["is_read"] is True

    dis_res = client.patch(f"/api/notifications/{first_id}", json={"is_dismissed": True})
    assert dis_res.status_code == 200
    assert dis_res.json()["is_dismissed"] is True


def test_exports_and_settings_persistence_and_clear_data(client, db_session):
    ingest_event(
        db_session,
        UsageEventCreate(
            event_id="exp-1",
            provider="OpenAI",
            model="gpt-4o",
            input_tokens=100,
            output_tokens=50,
            started_at=datetime(2026, 6, 1, 10, 0, 0, tzinfo=timezone.utc),
            tracking_source="openai_api",
            accuracy_status="verified",
        ),
    )

    csv_res = client.get("/api/exports/usage_events?format=csv")
    assert csv_res.status_code == 200
    assert "event_id,provider,model" in csv_res.text
    assert "exp-1,OpenAI,gpt-4o" in csv_res.text

    json_res = client.get("/api/exports/usage_events?format=json")
    assert json_res.status_code == 200
    parsed = json.loads(json_res.text)
    assert parsed["count"] == 1
    assert parsed["items"][0]["accuracy_status"] == "verified"

    # Settings persistence
    upd = client.patch("/api/settings", json={"general": {"display_name": "Antriksh Studio", "currency": "EUR"}})
    assert upd.status_code == 200
    assert upd.json()["general"]["display_name"] == "Antriksh Studio"
    assert client.get("/api/settings").json()["general"]["currency"] == "EUR"

    # Clear usage requires explicit confirmation
    no_conf = client.post("/api/settings/clear-usage", json={"confirm": False})
    assert no_conf.status_code == 422

    yes_conf = client.post("/api/settings/clear-usage", json={"confirm": True})
    assert yes_conf.status_code == 200
    assert yes_conf.json()["usage_events_deleted"] == 1
