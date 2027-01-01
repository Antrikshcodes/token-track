from collections.abc import Generator

from sqlalchemy import create_engine, event, text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Session, sessionmaker

from tokentrack.config import settings


class Base(DeclarativeBase):
    """Base for local SQLAlchemy models."""


def make_engine(database_url: str = settings.database_url) -> Engine:
    is_sqlite = database_url.startswith("sqlite")
    options = {"check_same_thread": False} if is_sqlite else {}
    eng = create_engine(database_url, connect_args=options, pool_pre_ping=True)
    if is_sqlite:
        @event.listens_for(eng, "connect")
        def _set_sqlite_pragmas(dbapi_conn, _connection_record):
            cursor = dbapi_conn.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            if database_url != "sqlite://":
                cursor.execute("PRAGMA journal_mode=WAL")
            cursor.close()
    return eng


engine = make_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


def get_session() -> Generator[Session, None, None]:
    with SessionLocal() as session:
        yield session


def database_ready() -> bool:
    try:
        with engine.connect() as connection:
            connection.execute(text("SELECT 1"))
        return True
    except Exception:
        return False
