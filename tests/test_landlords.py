"""Local landlord directory repository and UI tests."""

from __future__ import annotations

from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select
from sqlalchemy.orm import Session

from housing_hunter.database.engine import create_database_engine
from housing_hunter.database.models import Landlord, Listing
from housing_hunter.landlords.repository import LandlordRepository


def _repository(tmp_path: Path) -> tuple[LandlordRepository, object]:
    database_path = tmp_path / "landlords.sqlite3"
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database_path.as_posix()}")
    config.attributes["database_path"] = database_path
    config.attributes["backup_dir"] = tmp_path / "backups"
    command.upgrade(config, "head")
    engine = create_database_engine(database_path)
    return LandlordRepository(engine), engine


def test_landlord_directory_crud_search_and_provenance(tmp_path) -> None:
    repository, engine = _repository(tmp_path)
    try:
        identity = repository.create(
            name="  DEMO Fastigheter ",
            organization_number="556000-0000",
            website="https://landlord.example.test/",
            business_email="uthyrning@example.test",
            business_phone="08-123456",
            contact_source_url="https://landlord.example.test/kontakt",
            notes="DEMO publicly published business contact",
        )
        row = repository.get(identity)
        assert row is not None
        assert row.name == "DEMO Fastigheter"
        assert row.contact_source_url == "https://landlord.example.test/kontakt"
        assert repository.landlords("example.test")[0].id == identity
        assert repository.landlords("not found") == []
        assert repository.update(identity, business_phone="08-654321", notes="Updated DEMO")
        assert repository.get(identity).business_phone == "08-654321"  # type: ignore[union-attr]
        assert repository.delete(identity)
        assert repository.get(identity) is None
    finally:
        engine.dispose()


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("name", "  ", "namn"),
        ("business_email", "not an email", "e-postadress"),
        ("website", "javascript:alert(1)", r"HTTP\(S\)"),
        ("contact_source_url", "https://user:secret@example.test/", "inloggningsuppgifter"),
    ],
)
def test_landlord_rejects_missing_or_unsafe_contact_data(
    tmp_path, field: str, value: str, message: str
) -> None:
    repository, engine = _repository(tmp_path)
    try:
        values = {"name": "DEMO Landlord", field: value}
        with pytest.raises(ValueError, match=message):
            repository.create(**values)
    finally:
        engine.dispose()


def test_deleting_landlord_preserves_linked_listing_and_unlinks_it(tmp_path) -> None:
    repository, engine = _repository(tmp_path)
    try:
        identity = repository.create(name="DEMO Landlord")
        with Session(engine) as session, session.begin():
            listing = Listing(landlord_id=identity, area="DEMO Solna")
            session.add(listing)
            session.flush()
            listing_id = listing.id
        assert repository.get(identity).listing_count == 1  # type: ignore[union-attr]
        assert repository.delete(identity)
        with Session(engine) as session:
            preserved = session.scalar(select(Listing).where(Listing.id == listing_id))
            assert preserved is not None
            assert preserved.area == "DEMO Solna"
            assert preserved.landlord_id is None
            assert session.get(Landlord, identity) is None
    finally:
        engine.dispose()


def test_landlords_page_is_wired_and_searches_local_records(qtbot, tmp_path) -> None:
    from housing_hunter.config.settings import AppSettings, SettingsStore
    from housing_hunter.ui.main_window import MainWindow
    from housing_hunter.ui.views.landlords_page import LandlordsPage

    repository, engine = _repository(tmp_path)
    try:
        repository.create(
            name="DEMO Solna Hyra",
            contact_source_url="https://landlord.example.test/contact",
        )
        window = MainWindow(
            settings_store=SettingsStore(tmp_path / "settings.json"),
            settings=AppSettings(),
            landlord_repository=repository,
        )
        qtbot.addWidget(window)
        window.navigation.setCurrentRow(5)
        page = window.pages.currentWidget()
        assert isinstance(page, LandlordsPage)
        assert page.table.rowCount() == 1
        assert page.table.item(0, 5).text() == "https://landlord.example.test/contact"
        page.search_input.setText("no such landlord")
        assert page.table.rowCount() == 0
    finally:
        engine.dispose()
