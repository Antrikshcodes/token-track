from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import create_engine, inspect

from tokentrack.config import settings


def test_initial_migration_upgrades_and_downgrades_isolated_database(tmp_path, monkeypatch):
    database = tmp_path / "migration-test.sqlite3"
    monkeypatch.setattr(settings, "database_url", f"sqlite:///{database}")
    config = Config(str(Path(__file__).parents[1] / "alembic.ini"))
    command.upgrade(config, "head")
    engine = create_engine(f"sqlite:///{database}")
    expected = {"providers", "models", "agents", "projects", "sessions", "usage_events", "activity_events", "cost_rates", "integration_states", "budgets", "notifications", "user_settings", "alembic_version"}
    assert expected.issubset(set(inspect(engine).get_table_names()))
    model_columns = {col["name"] for col in inspect(engine).get_columns("models")}
    assert {"family", "parameter_size", "quantization_level", "is_installed"}.issubset(model_columns)
    session_columns = {col["name"] for col in inspect(engine).get_columns("sessions")}
    assert {"session_identifier", "status", "active_duration_seconds"}.issubset(session_columns)
    command.downgrade(config, "base")
    assert inspect(engine).get_table_names() == ["alembic_version"]
    engine.dispose()
