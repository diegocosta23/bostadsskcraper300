"""Validated, non-secret application settings stored as JSON."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Self

DEFAULT_SCORE_WEIGHTS: dict[str, int] = {
    "queue_free": 25,
    "rent_vs_budget": 15,
    "immediate_availability": 15,
    "confirmed_contract": 10,
    "direct_landlord_contact": 10,
    "verified_application_procedure": 10,
    "publication_recency": 10,
    "room_fit": 5,
}

DEFAULT_NOTIFICATION_PREFERENCES: dict[str, bool] = {
    "new_apartments": True,
    "new_landlords": True,
    "off_market": True,
    "referrals": True,
    "application_followups": True,
    "availability_changes": True,
    "failed_scans": True,
}


@dataclass(frozen=True, slots=True)
class AppSettings:
    """User-adjustable search and scheduler defaults; never contains credentials."""

    locations: tuple[str, ...] = ("Solna", "Sundbyberg")
    max_monthly_cost_sek: int = 12_000
    min_rooms: int = 1
    max_rooms: int = 2
    contract_type: str = "first_hand"
    duration_type: str = "indefinite"
    queue_points_required: bool = False
    move_in_preference: str = "as_soon_as_possible"
    scan_interval_hours: int = 3
    stale_after_days: int = 7
    timezone: str = "Europe/Stockholm"
    default_sort: str = "rent_ascending"
    score_weights: dict[str, int] = field(default_factory=lambda: DEFAULT_SCORE_WEIGHTS.copy())
    notification_preferences: dict[str, bool] = field(
        default_factory=lambda: DEFAULT_NOTIFICATION_PREFERENCES.copy()
    )

    def __post_init__(self) -> None:
        if (
            not self.locations
            or isinstance(self.locations, str)
            or any(not isinstance(item, str) or not item.strip() for item in self.locations)
        ):
            raise ValueError("At least one non-empty search location is required.")
        if self.max_monthly_cost_sek <= 0:
            raise ValueError("Maximum monthly cost must be greater than zero.")
        if self.min_rooms < 1 or self.max_rooms < self.min_rooms:
            raise ValueError("Room range must satisfy 1 <= min_rooms <= max_rooms.")
        if not 1 <= self.scan_interval_hours <= 168:
            raise ValueError("Scan interval must be between 1 and 168 hours.")
        if not 1 <= self.stale_after_days <= 90:
            raise ValueError("Stale period must be between 1 and 90 days.")
        if set(self.score_weights) != set(DEFAULT_SCORE_WEIGHTS):
            raise ValueError("Score weights must contain exactly the configured score factors.")
        if any(not isinstance(value, int) or value < 0 for value in self.score_weights.values()):
            raise ValueError("Score weights must be non-negative integers.")
        if sum(self.score_weights.values()) != 100:
            raise ValueError("Score weights must sum to 100.")
        if set(self.notification_preferences) != set(DEFAULT_NOTIFICATION_PREFERENCES):
            raise ValueError("Notification preferences must contain all supported categories.")
        if any(not isinstance(value, bool) for value in self.notification_preferences.values()):
            raise ValueError("Notification preferences must be boolean values.")

    @classmethod
    def from_mapping(cls, values: dict[str, Any]) -> Self:
        """Create settings from JSON-compatible values and reject unknown keys."""
        allowed = set(cls.__dataclass_fields__)
        unknown = set(values) - allowed
        if unknown:
            raise ValueError(f"Unknown setting(s): {', '.join(sorted(unknown))}")
        normalized = dict(values)
        if "locations" in normalized:
            if not isinstance(normalized["locations"], (list, tuple)):
                raise ValueError("Locations must be a list of location names.")
            normalized["locations"] = tuple(normalized["locations"])
        return cls(**normalized)

    def to_mapping(self) -> dict[str, Any]:
        """Return a JSON-compatible copy of these settings."""
        result = asdict(self)
        result["locations"] = list(self.locations)
        return result


class SettingsStore:
    """Load and atomically save settings in the user's data directory."""

    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> AppSettings:
        """Load settings, returning validated defaults when no file exists."""
        if not self.path.exists():
            return AppSettings()
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as exc:
            raise ValueError(f"Could not read settings file {self.path}: {exc}") from exc
        if not isinstance(raw, dict):
            raise ValueError("Settings file must contain a JSON object.")
        return AppSettings.from_mapping(raw)

    def save(self, settings: AppSettings) -> None:
        """Persist settings with a replace operation to avoid partial writes."""
        self.path.parent.mkdir(parents=True, exist_ok=True)
        fd, temporary_name = tempfile.mkstemp(
            prefix=f".{self.path.name}.", suffix=".tmp", dir=self.path.parent
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
                json.dump(settings.to_mapping(), stream, ensure_ascii=False, indent=2)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temporary_name, self.path)
        except OSError:
            try:
                os.unlink(temporary_name)
            except OSError:
                pass
            raise
