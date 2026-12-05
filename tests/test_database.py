"""Database initialization, model persistence, and backup tests."""

from __future__ import annotations

import sqlite3
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect, select, text
from sqlalchemy.orm import Session

from housing_hunter.database.backup import backup_database
from housing_hunter.database.bootstrap import initialize_user_database
from housing_hunter.database.engine import create_database_engine
from housing_hunter.database.models import (
    Listing,
    ListingSource,
    ListingStatus,
    Source,
    SourceAccessMethod,
    SourceStatus,
)
from housing_hunter.database.paths import AppPaths

EXPECTED_TABLES = {
    "applications",
    "contacts",
    "criterion_evaluations",
    "discovery_candidates",
    "event_log",
    "landlords",
    "listing_observations",
    "listing_links",
    "listing_sources",
    "listings",
    "notifications",
    "off_market_opportunities",
    "referral_events",
    "referrals",
    "scan_runs",
    "scan_source_results",
    "score_explanations",
    "search_history",
    "settings",
    "sources",
    "verification_history",
}


def _alembic_config(database_path: Path, backup_dir: Path) -> Config:
    project_root = Path(__file__).resolve().parents[1]
    config = Config(str(project_root / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database_path.resolve().as_posix()}")
    config.attributes["database_path"] = database_path.resolve()
    config.attributes["backup_dir"] = backup_dir.resolve()
    return config


def test_migration_creates_all_specified_tables_and_indexes(tmp_path) -> None:
    database_path = tmp_path / "app.sqlite3"
    backup_dir = tmp_path / "backups"
    config = _alembic_config(database_path, backup_dir)
    command.upgrade(config, "head")
    command.check(config)

    engine = create_database_engine(database_path)
    try:
        inspector = inspect(engine)
        assert EXPECTED_TABLES <= set(inspector.get_table_names())
        assert {index["name"] for index in inspector.get_indexes("listings")} >= {
            "ix_listings_status_area",
            "ix_listings_rent",
            "ix_listings_last_verified",
        }
        with engine.connect() as connection:
            assert connection.scalar(text("PRAGMA foreign_keys")) == 1
    finally:
        engine.dispose()


def test_sources_and_listings_persist_with_provenance(tmp_path) -> None:
    database_path = tmp_path / "app.sqlite3"
    command.upgrade(_alembic_config(database_path, tmp_path / "backups"), "head")
    engine = create_database_engine(database_path)
    try:
        with Session(engine) as session, session.begin():
            source = Source(
                name="Manual candidate",
                category="private_landlord",
                base_url="https://example.invalid",
                original_url="https://example.invalid/vacancies",
                access_method=SourceAccessMethod.MANUAL,
                status=SourceStatus.DISCOVERED,
            )
            session.add(source)
            session.flush()
            listing = Listing(
                source_id=source.id,
                area="Solna",
                base_rent_sek=10_000,
                total_cost_verified=False,
                status=ListingStatus.UNVERIFIED,
            )
            session.add(listing)
            session.flush()
            session.add(
                ListingSource(
                    listing_id=listing.id,
                    source_id=source.id,
                    original_url="https://example.invalid/ad/1",
                    normalized_url="https://example.invalid/ad/1",
                )
            )
            listing_id = listing.id

        with Session(engine) as session:
            saved = session.scalar(select(Listing).where(Listing.id == listing_id))
            assert saved is not None
            assert saved.area == "Solna"
            assert saved.status == ListingStatus.UNVERIFIED
            assert saved.total_cost_verified is False
        with engine.connect() as connection:
            assert connection.scalar(text("SELECT access_method FROM sources")) == "manual"
    finally:
        engine.dispose()


def test_pending_migration_backs_up_existing_database(tmp_path) -> None:
    database_path = tmp_path / "existing.sqlite3"
    backup_dir = tmp_path / "backups"
    with sqlite3.connect(database_path) as connection:
        connection.execute("CREATE TABLE retained_data (value TEXT NOT NULL)")
        connection.execute("INSERT INTO retained_data VALUES ('keep me')")

    command.upgrade(_alembic_config(database_path, backup_dir), "head")

    backups = list(backup_dir.glob("*.sqlite3"))
    assert len(backups) == 1
    with sqlite3.connect(backups[0]) as backup:
        assert backup.execute("SELECT value FROM retained_data").fetchone() == ("keep me",)


def test_explicit_backup_is_consistent_and_timestamped(tmp_path) -> None:
    database_path = tmp_path / "app.sqlite3"
    with sqlite3.connect(database_path) as connection:
        connection.execute("CREATE TABLE sample (value INTEGER)")
        connection.execute("INSERT INTO sample VALUES (42)")

    backup = backup_database(database_path)

    assert backup.is_file()
    assert backup.parent == tmp_path / "backups"
    with sqlite3.connect(backup) as connection:
        assert connection.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert connection.execute("SELECT value FROM sample").fetchone() == (42,)


def test_app_paths_keep_user_data_outside_install_dir(tmp_path) -> None:
    paths = AppPaths(tmp_path / "AppData" / "HousingHunter")

    assert paths.database.parent == paths.settings.parent == paths.data_dir
    assert paths.logs == paths.data_dir / "logs"
    assert paths.backups == paths.data_dir / "backups"


def test_user_database_initialization_uses_injected_data_dir(tmp_path) -> None:
    paths = AppPaths(tmp_path / "Housing Hunter Data")

    database_path = initialize_user_database(paths)

    assert database_path == paths.database
    assert paths.settings.parent == paths.data_dir
    engine = create_database_engine(database_path)
    try:
        assert EXPECTED_TABLES <= set(inspect(engine).get_table_names())
    finally:
        engine.dispose()
