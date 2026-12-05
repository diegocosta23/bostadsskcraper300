"""Start the Housing Hunter PySide6 desktop application."""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication

from housing_hunter.applications.repository import ApplicationRepository
from housing_hunter.config.settings import SettingsStore
from housing_hunter.database.bootstrap import initialize_user_database
from housing_hunter.database.engine import create_database_engine
from housing_hunter.database.paths import AppPaths
from housing_hunter.discovery.repository import DiscoveryRepository
from housing_hunter.landlords.repository import LandlordRepository
from housing_hunter.listings.repository import ListingRepository
from housing_hunter.network.repository import NetworkRepository
from housing_hunter.scans.repository import MonitoringRepository
from housing_hunter.scans.scheduler import ScanScheduler
from housing_hunter.scans.service import ScanCoordinator
from housing_hunter.sources.registry import SourceRegistry
from housing_hunter.ui.main_window import MainWindow
from housing_hunter.ui.theme import dark_blue_stylesheet


def main(argv: list[str] | None = None) -> int:
    """Initialize local data, show the main window, and run the Qt event loop."""
    parser = argparse.ArgumentParser(description="Initialize Housing Hunter's local data store.")
    parser.add_argument(
        "--data-dir",
        type=Path,
        help="Override the user data directory (useful for isolated setup and support).",
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    paths = AppPaths(args.data_dir) if args.data_dir else AppPaths.default()
    settings_store = SettingsStore(paths.settings)
    settings = settings_store.load()
    settings_store.save(settings)
    database_path = initialize_user_database(paths)
    logging.info("Housing Hunter local database is ready: %s", database_path)
    engine = create_database_engine(database_path)

    application = QApplication([sys.argv[0]])
    application.setApplicationName("Housing Hunter")
    application.setStyle("Fusion")
    application.setStyleSheet(dark_blue_stylesheet())
    source_registry = SourceRegistry(engine)
    scan_scheduler = ScanScheduler(
        ScanCoordinator(engine, source_registry, settings),
        interval_hours=settings.scan_interval_hours,
    )
    window = MainWindow(
        settings_store=settings_store,
        settings=settings,
        listing_repository=ListingRepository(engine),
        discovery_repository=DiscoveryRepository(engine),
        source_registry=source_registry,
        network_repository=NetworkRepository(engine, settings),
        landlord_repository=LandlordRepository(engine, settings),
        application_repository=ApplicationRepository(engine),
        monitoring_repository=MonitoringRepository(engine),
        scan_scheduler=scan_scheduler,
    )
    scan_scheduler.start()
    window.show()
    try:
        return application.exec()
    finally:
        scan_scheduler.stop()
        engine.dispose()


if __name__ == "__main__":
    raise SystemExit(main())
