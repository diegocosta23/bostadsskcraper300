"""SQLite engine creation with per-connection safety settings."""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import URL, Engine, create_engine, event


def create_database_engine(database_path: Path, *, echo: bool = False) -> Engine:
    """Create a SQLite engine and ensure foreign keys and a busy timeout are active."""
    database_path = database_path.expanduser().resolve()
    database_path.parent.mkdir(parents=True, exist_ok=True)
    url = URL.create("sqlite", database=str(database_path))
    engine = create_engine(url, echo=echo, connect_args={"check_same_thread": False})

    @event.listens_for(engine, "connect")
    def _configure_sqlite(dbapi_connection: object, _connection_record: object) -> None:
        cursor = dbapi_connection.cursor()  # type: ignore[attr-defined]
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()

    return engine
