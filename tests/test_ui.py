"""Offscreen tests for the navigation shell and editable settings view."""

from pathlib import Path

from alembic import command
from alembic.config import Config

from housing_hunter.applications.repository import ApplicationRepository
from housing_hunter.config.settings import AppSettings, SettingsStore
from housing_hunter.database.engine import create_database_engine
from housing_hunter.discovery.repository import DiscoveryRepository
from housing_hunter.network.repository import NetworkRepository
from housing_hunter.scans.repository import MonitoringRepository
from housing_hunter.scans.scheduler import ScanScheduler
from housing_hunter.scans.service import ScanCoordinator
from housing_hunter.sources.registry import SourceRegistry
from housing_hunter.ui.main_window import NAVIGATION_ITEMS, MainWindow
from housing_hunter.ui.views.applications_page import ApplicationsPage
from housing_hunter.ui.views.discovery_page import DiscoveryPage
from housing_hunter.ui.views.monitoring_page import MonitoringPage
from housing_hunter.ui.views.network_page import NetworkPage
from housing_hunter.ui.views.sources_page import SourcesPage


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


def test_discovery_and_source_registry_pages_use_real_empty_database(qtbot, tmp_path) -> None:
    database_path = tmp_path / "app.sqlite3"
    project_root = Path(__file__).resolve().parents[1]
    config = Config(str(project_root / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database_path.as_posix()}")
    config.attributes["database_path"] = database_path
    config.attributes["backup_dir"] = tmp_path / "backups"
    command.upgrade(config, "head")
    engine = create_database_engine(database_path)
    try:
        window = MainWindow(
            settings_store=SettingsStore(tmp_path / "settings.json"),
            settings=AppSettings(),
            discovery_repository=DiscoveryRepository(engine),
            source_registry=SourceRegistry(engine),
            network_repository=NetworkRepository(engine),
            application_repository=ApplicationRepository(engine),
            monitoring_repository=MonitoringRepository(engine),
            scan_scheduler=ScanScheduler(ScanCoordinator(engine, SourceRegistry(engine))),
        )
        qtbot.addWidget(window)
        window.navigation.setCurrentRow(3)
        assert isinstance(window.pages.currentWidget(), DiscoveryPage)
        window.navigation.setCurrentRow(4)
        network_page = window.pages.currentWidget()
        assert isinstance(network_page, NetworkPage)
        assert network_page.tabs.count() == 3
        window.navigation.setCurrentRow(8)
        assert isinstance(window.pages.currentWidget(), ApplicationsPage)
        window.navigation.setCurrentRow(10)
        assert isinstance(window.pages.currentWidget(), MonitoringPage)
        window.navigation.setCurrentRow(9)
        source_page = window.pages.currentWidget()
        assert isinstance(source_page, SourcesPage)
        assert source_page.table.rowCount() == 0
        window.navigation.setCurrentRow(3)
        discovery_page = window.pages.currentWidget()
        assert isinstance(discovery_page, DiscoveryPage)
        discovery_page.title_input.setText("User-supplied test source")
        discovery_page.url_input.setText("https://user.example.test/vacancies")
        discovery_page.category_input.setCurrentIndex(
            discovery_page.category_input.findData("private_landlord")
        )
        discovery_page.classification_input.setCurrentIndex(
            discovery_page.classification_input.findData("landlord")
        )
        discovery_page.save_button.click()
        assert discovery_page.candidate_table.rowCount() == 1
    finally:
        engine.dispose()
