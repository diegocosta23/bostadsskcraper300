"""Database migration entry point used by the application."""

from __future__ import annotations

import sys
from pathlib import Path

from alembic import command
from alembic.config import Config

from housing_hunter.database.paths import AppPaths


def upgrade_database(database_path: Path, backup_dir: Path | None = None) -> None:
    """Upgrade a local database to the latest Alembic revision."""
    project_root = (
        Path(sys.__dict__["_MEIPASS"])
        if getattr(sys, "frozen", False)
        else Path(__file__).resolve().parents[3]
    )
    config = Config(str(project_root / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database_path.resolve().as_posix()}")
    config.attributes["database_path"] = database_path.resolve()
    config.attributes["backup_dir"] = backup_dir.resolve() if backup_dir else None
    command.upgrade(config, "head")


def initialize_user_database(paths: AppPaths | None = None) -> Path:
    """Ensure directories and upgrade the user's persistent database."""
    resolved = paths or AppPaths.default()
    resolved.data_dir.mkdir(parents=True, exist_ok=True)
    resolved.logs.mkdir(parents=True, exist_ok=True)
    resolved.backups.mkdir(parents=True, exist_ok=True)
    upgrade_database(resolved.database, resolved.backups)
    return resolved.database
