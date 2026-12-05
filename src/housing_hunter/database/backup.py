"""Consistent SQLite backups using SQLite's online backup API."""

from __future__ import annotations

import os
import sqlite3
from datetime import UTC, datetime
from pathlib import Path


class BackupError(RuntimeError):
    """Raised when a consistent database backup cannot be created."""


def backup_database(database_path: Path, backup_dir: Path | None = None) -> Path:
    """Create and verify a timestamped backup without copying a live DB file blindly."""
    database_path = database_path.expanduser().resolve()
    if not database_path.is_file():
        raise BackupError(f"Database does not exist: {database_path}")
    target_dir = (backup_dir or database_path.parent / "backups").expanduser().resolve()
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%S%fZ")
    target = target_dir / f"{database_path.stem}-{stamp}.sqlite3"
    temporary = target.with_suffix(".tmp")
    source: sqlite3.Connection | None = None
    destination: sqlite3.Connection | None = None
    try:
        source = sqlite3.connect(database_path)
        destination = sqlite3.connect(temporary)
        source.backup(destination)
        result = destination.execute("PRAGMA integrity_check").fetchone()
        if result is None or result[0] != "ok":
            raise BackupError(f"Backup integrity check failed: {result}")
        destination.close()
        destination = None
        source.close()
        source = None
        os.replace(temporary, target)
    except (OSError, sqlite3.Error) as exc:
        if destination is not None:
            destination.close()
        if source is not None:
            source.close()
        temporary.unlink(missing_ok=True)
        if isinstance(exc, BackupError):
            raise
        raise BackupError(f"Could not back up database {database_path}: {exc}") from exc
    except BackupError:
        if destination is not None:
            destination.close()
        if source is not None:
            source.close()
        temporary.unlink(missing_ok=True)
        raise
    return target
