"""Paths for persistent per-user application data."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from platformdirs import user_data_dir


@dataclass(frozen=True, slots=True)
class AppPaths:
    """Resolved database, settings, log, and backup locations."""

    data_dir: Path

    @classmethod
    def default(cls) -> AppPaths:
        """Return the platform-standard per-user data directory."""
        return cls(Path(user_data_dir("HousingHunter", appauthor=False)))

    @property
    def database(self) -> Path:
        return self.data_dir / "housing_hunter.sqlite3"

    @property
    def settings(self) -> Path:
        return self.data_dir / "settings.json"

    @property
    def logs(self) -> Path:
        return self.data_dir / "logs"

    @property
    def backups(self) -> Path:
        return self.data_dir / "backups"
