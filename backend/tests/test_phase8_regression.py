"""Phase 8 MVP stabilization regression tests (security, CSV escaping, backup/restore)."""
from __future__ import annotations

import shutil
import sqlite3
from datetime import datetime, timezone

from tokentrack.schemas import UsageEventCreate
from tokentrack.services import ingest_event


def test_csv_export_escapes_formula_injection(client, db_session):
    ingest_event(
        db_session,
        UsageEventCreate(
            event_id="csv-sec-1",
            provider="OpenAI",
            model="=CMD|'/C calc'!A0",
            input_tokens=10,
            output_tokens=5,
            started_at=datetime(2026, 7, 1, 10, 0, 0, tzinfo=timezone.utc),
            tracking_source="openai_api",
            accuracy_status="verified",
        ),
    )
    res = client.get("/api/exports/usage_events?format=csv")
    assert res.status_code == 200
    assert "'=CMD" in res.text


def test_sqlite_backup_and_restore_round_trip(tmp_path):
    db_file = tmp_path / "primary.sqlite3"
    backup_file = tmp_path / "backup.sqlite3"

    conn = sqlite3.connect(db_file)
    conn.execute("CREATE TABLE sample (id INTEGER PRIMARY KEY, val TEXT)")
    conn.execute("INSERT INTO sample (val) VALUES ('tokentrack-mvp')")
    conn.commit()
    conn.close()

    shutil.copy2(db_file, backup_file)
    db_file.unlink()
    shutil.copy2(backup_file, db_file)

    restored = sqlite3.connect(db_file)
    row = restored.execute("SELECT val FROM sample").fetchone()
    restored.close()
    assert row == ("tokentrack-mvp",)
