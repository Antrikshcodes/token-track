# Database

SQLite is the local database. The API reads `TOKENTRACK_DATABASE_URL`; the default is `sqlite:///./tokentrack.db` relative to the service working directory. SQLite is created on first connection and remains ignored by Git.

The SQLAlchemy engine and session dependency are in `backend/src/tokentrack/database.py`. Migrations `0001_initial`, `0002_ollama_integration`, `0003_agent_time_intelligence`, and `0004_phase7_budgets_alerts_settings` manage `providers`, `models`, `agents`, `projects`, `sessions`, `usage_events`, `activity_events`, `cost_rates`, `integration_states`, `budgets`, `notifications`, and `user_settings`. Foreign keys use `RESTRICT` for provider/model rows referenced by usage and `SET NULL` for optional attribution (preserving historical usage when projects, agents, or sessions are deleted). Query indexes cover event time, activity time, notification time, and provider/model/project dimensions.

## Migration workflow

From `backend/`, use `alembic upgrade head` to create or advance the schema, `alembic current` to inspect its version, and `alembic downgrade -1` to reverse the latest revision. Migrations do not run on API startup. Back up a real local database before schema changes. The initial migration downgrade removes its schema and is intended for a database created by that migration with no user data to preserve.

Token counts a source cannot provide remain `NULL`. Total tokens are derived from input plus output only when both are known. Cached and reasoning values remain separate subsets. See [ARCHITECTURE.md](ARCHITECTURE.md) for event and calculation details.
