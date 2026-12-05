"""Offscreen tests for the navigation shell and editable settings view."""

from housing_hunter.config.settings import AppSettings, SettingsStore
from housing_hunter.ui.main_window import NAVIGATION_ITEMS, MainWindow


def test_main_window_has_twelve_pages_and_switches_views(qtbot, tmp_path) -> None:
    store = SettingsStore(tmp_path / "settings.json")
    window = MainWindow(settings_store=store, settings=AppSettings())
    qtbot.addWidget(window)
    window.show()

    assert window.navigation.count() == 12
    assert window.pages.count() == 12
    assert tuple(window.navigation.item(i).text() for i in range(12)) == tuple(
        label for label, _ in NAVIGATION_ITEMS
    )

    window.navigation.setCurrentRow(9)
    assert window.pages.currentIndex() == 9
    assert window.navigation.currentItem().text() == "Källor"


def test_settings_page_persists_valid_changes(qtbot, tmp_path) -> None:
    store = SettingsStore(tmp_path / "settings.json")
    window = MainWindow(settings_store=store, settings=AppSettings())
    qtbot.addWidget(window)
    window.navigation.setCurrentRow(11)

    assert window.settings_page is not None
    window.settings_page.max_cost_input.setValue(11_500)
    window.settings_page.locations_input.setText("Solna, Sundbyberg, Råsunda")
    window.settings_page.weight_inputs["queue_free"].setValue(20)
    window.settings_page.weight_inputs["rent_vs_budget"].setValue(20)
    window.settings_page.save_button.click()

    saved = store.load()
    assert saved.max_monthly_cost_sek == 11_500
    assert saved.locations == ("Solna", "Sundbyberg", "Råsunda")
    assert saved.score_weights["queue_free"] == 20
    assert saved.score_weights["rent_vs_budget"] == 20
    assert window.settings == saved
    assert window.dashboard_page is not None
    assert window.dashboard_page.cost_value.text() == "11 500 kr/mån"
    assert "sparats" in window.settings_page.feedback_label.text()


def test_invalid_empty_location_is_not_saved(qtbot, tmp_path) -> None:
    store = SettingsStore(tmp_path / "settings.json")
    window = MainWindow(settings_store=store, settings=AppSettings())
    qtbot.addWidget(window)
    assert window.settings_page is not None
    window.settings_page.locations_input.clear()

    window.settings_page.save_button.click()

    assert not store.path.exists()
    assert "kunde inte sparas" in window.settings_page.feedback_label.text()


def test_score_weights_must_sum_to_one_hundred(qtbot, tmp_path) -> None:
    store = SettingsStore(tmp_path / "settings.json")
    window = MainWindow(settings_store=store, settings=AppSettings())
    qtbot.addWidget(window)
    assert window.settings_page is not None
    window.settings_page.weight_inputs["queue_free"].setValue(24)

    window.settings_page.save_button.click()

    assert not store.path.exists()
    assert "summera till 100" in window.settings_page.feedback_label.text()
