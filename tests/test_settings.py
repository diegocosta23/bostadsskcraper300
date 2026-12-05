"""Configuration validation and persistence tests."""

import json

import pytest
from PySide6.QtCore import Qt

from housing_hunter.config.settings import AppSettings, SettingsStore
from housing_hunter.ui.views.settings_page import SettingsPage


def test_default_settings_match_product_defaults() -> None:
    settings = AppSettings()

    assert settings.locations == ("Solna", "Sundbyberg")
    assert settings.max_monthly_cost_sek == 12_000
    assert (settings.min_rooms, settings.max_rooms) == (1, 2)
    assert settings.scan_interval_hours == 3
    assert settings.stale_after_days == 7
    assert sum(settings.score_weights.values()) == 100
    assert set(settings.notification_preferences) == {
        "new_apartments",
        "new_landlords",
        "off_market",
        "referrals",
        "application_followups",
        "availability_changes",
        "failed_scans",
    }


def test_store_loads_defaults_and_round_trips(tmp_path) -> None:
    path = tmp_path / "user data" / "settings.json"
    store = SettingsStore(path)

    assert store.load() == AppSettings()
    custom = AppSettings(locations=("Solna",), max_monthly_cost_sek=11_500)
    store.save(custom)

    assert store.load() == custom
    assert json.loads(path.read_text(encoding="utf-8"))["locations"] == ["Solna"]


@pytest.mark.parametrize(
    "values",
    [
        {"max_monthly_cost_sek": 0},
        {"min_rooms": 0},
        {"min_rooms": 3, "max_rooms": 2},
        {"scan_interval_hours": 0},
        {"stale_after_days": 91},
        {"locations": "Solna"},
        {"unknown_setting": True},
        {"score_weights": {"queue_free": 100}},
    ],
)
def test_invalid_settings_are_rejected(values) -> None:
    with pytest.raises(ValueError):
        AppSettings.from_mapping(values)


def test_malformed_settings_file_is_not_silently_reset(tmp_path) -> None:
    path = tmp_path / "settings.json"
    path.write_text("{broken", encoding="utf-8")

    with pytest.raises(ValueError, match="Could not read settings"):
        SettingsStore(path).load()


def test_notification_preferences_round_trip_and_validate(tmp_path) -> None:
    path = tmp_path / "settings.json"
    preferences = AppSettings().notification_preferences
    preferences["new_landlords"] = False
    settings = AppSettings(notification_preferences=preferences)
    store = SettingsStore(path)
    store.save(settings)
    assert store.load() == settings
    with pytest.raises(ValueError, match="boolean"):
        AppSettings(notification_preferences={**preferences, "new_landlords": 0})


def test_notification_preferences_are_editable_in_settings_page(qtbot, tmp_path) -> None:
    store = SettingsStore(tmp_path / "settings.json")
    page = SettingsPage(store, AppSettings())
    qtbot.addWidget(page)
    page.notification_inputs["failed_scans"].setChecked(False)
    qtbot.mouseClick(page.save_button, Qt.MouseButton.LeftButton)
    assert store.load().notification_preferences["failed_scans"] is False
