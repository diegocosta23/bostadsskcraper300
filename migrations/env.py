"""Alembic environment with an automatic pre-migration SQLite backup."""

from __future__ import annotations

from logging.config import fileConfig
from pathlib import Path
from typing import Any

from alembic import context
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from sqlalchemy import engine_from_config, pool

from housing_hunter.database import models  # noqa: F401
from housing_hunter.database.backup import backup_database
from housing_hunter.database.base import Base

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    """Run migrations in offline SQL generation mode."""
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        compare_type=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def _backup_before_upgrade(connection: Any) -> None:
    """Back up an existing SQLite DB when a revision is pending."""
    if connection.dialect.name != "sqlite":
        return
    database_path = config.attributes.get("database_path")
    if database_path is None:
        database_path = Path(connection.engine.url.database or "").resolve()
    database_path = Path(database_path)
    if not database_path.is_file() or database_path.stat().st_size == 0:
        return
    current_revision = MigrationContext.configure(connection).get_current_revision()
    head_revision = ScriptDirectory.from_config(config).get_current_head()
    if current_revision != head_revision:
        backup_dir = config.attributes.get("backup_dir")
        backup_database(database_path, Path(backup_dir) if backup_dir else None)


def run_migrations_online() -> None:
    """Run migrations using the configured database connection."""
    configured_connection = config.attributes.get("connection")
    if configured_connection is not None:
        _run_with_connection(configured_connection)
        return
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        _run_with_connection(connection)


def _run_with_connection(connection: Any) -> None:
    _backup_before_upgrade(connection)
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        transaction_per_migration=True,
    )
    with context.begin_transaction():
        context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
