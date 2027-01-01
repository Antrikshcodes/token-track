# Database

SQLite is the local database. The API reads `TOKENTRACK_DATABASE_URL`; the default is `sqlite:///./tokentrack.db` relative to the service working directory. SQLite is created on first connection and remains ignored by Git.

The SQLAlchemy engine and session dependency are in `backend/src/tokentrack/database.py`. Phase 1 only verifies connectivity. Schema models, foreign keys, indexes, and Alembic migrations will be introduced with the tracking engine in Phase 2.
