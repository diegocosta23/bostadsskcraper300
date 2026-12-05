"""Current command-line bootstrap; the PySide6 window arrives in Phase 3."""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

from housing_hunter.config.settings import SettingsStore
from housing_hunter.database.bootstrap import initialize_user_database
from housing_hunter.database.paths import AppPaths


def main() -> int:
    """Initialize settings and schema, then report their local paths."""
    parser = argparse.ArgumentParser(description="Initialize Housing Hunter's local data store.")
    parser.add_argument(
        "--data-dir",
        type=Path,
        help="Override the user data directory (useful for isolated setup and support).",
    )
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    paths = AppPaths(args.data_dir) if args.data_dir else AppPaths.default()
    settings_store = SettingsStore(paths.settings)
    settings = settings_store.load()
    settings_store.save(settings)
    database_path = initialize_user_database(paths)
    logging.info("Housing Hunter local database is ready: %s", database_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
