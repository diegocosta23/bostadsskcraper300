"""Draft, encryption, and exact-approval invariant tests using isolated SQLite."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy.orm import Session

from housing_hunter.applications.crypto import protect, unprotect
from housing_hunter.applications.repository import ApplicationRepository
from housing_hunter.config.settings import AppSettings, SettingsStore
from housing_hunter.database.engine import create_database_engine
from housing_hunter.database.models import Listing, ListingStatus
from housing_hunter.listings.repository import ListingRepository
from housing_hunter.ui.main_window import MainWindow
from housing_hunter.ui.views.applications_page import ApplicationsPage
from housing_hunter.ui.views.listings_page import ListingsPage


def _repository(tmp_path: Path) -> tuple[ApplicationRepository, object, str]:
    db = tmp_path / "applications.sqlite3"
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{db.as_posix()}")
    config.attributes["database_path"] = db
    config.attributes["backup_dir"] = tmp_path / "backups"
    command.upgrade(config, "head")
    engine = create_database_engine(db)
    with Session(engine) as session:
        listing = Listing(area="Solna", rooms=2, application_procedure="Contact by email")
        session.add(listing)
        session.flush()
        listing_id = listing.id
        session.commit()
    return ApplicationRepository(engine), engine, listing_id


def test_submission_gate_binds_exact_recipient_and_message(tmp_path) -> None:
    repo, engine, listing_id = _repository(tmp_path)
    try:
        application_id = repo.create_draft(listing_id)
        draft = repo.list_recent()[0].draft_text
        assert "Solna" in draft and "2 rum" in draft
        with Session(engine) as session:
            assert session.get(Listing, listing_id).status == ListingStatus.APPLICATION_PREPARED
        with pytest.raises(ValueError, match="blocked"):
            repo.mark_submitted(application_id, recipient="owner@example.test", message=draft)
        repo.update_draft(application_id, recipient="owner@example.test", message=draft + "\nTack")
        final_text = draft + "\nTack"
        with pytest.raises(ValueError, match="Explicit confirmation"):
            repo.approve_exact_content(
                application_id,
                recipient="owner@example.test",
                message=final_text,
                explicitly_confirmed=False,
            )
        repo.approve_exact_content(
            application_id,
            recipient="owner@example.test",
            message=final_text,
            explicitly_confirmed=True,
        )
        assert repo.is_exactly_approved(
            application_id, recipient="owner@example.test", message=final_text
        )
        assert not repo.is_exactly_approved(
            application_id, recipient="other@example.test", message=final_text
        )
        with pytest.raises(ValueError, match="blocked"):
            repo.mark_submitted(
                application_id, recipient="owner@example.test", message=final_text + "!"
            )
        assert repo.mark_submitted(
            application_id,
            recipient="owner@example.test",
            message=final_text,
            follow_up_at=datetime.now(UTC) + timedelta(days=3),
        )
        with Session(engine) as session:
            assert session.get(Listing, listing_id).status == ListingStatus.APPLIED
        assert repo.update_follow_up(
            application_id, follow_up_at=datetime.now(UTC) + timedelta(days=4)
        )
        assert repo.list_recent()[0].status.value == "submitted"
        with pytest.raises(ValueError, match="redigeras som utkast"):
            repo.update_draft(application_id, recipient="owner@example.test", message=final_text)
        assert repo.delete(application_id)
    finally:
        engine.dispose()


def test_windows_dpapi_encrypts_and_decrypts_profile() -> None:
    protected = protect(b'{"name":"DEMO applicant"}')
    assert protected.startswith("dpapi:")
    assert "DEMO applicant" not in protected
    assert unprotect(protected) == b'{"name":"DEMO applicant"}'


def test_listing_action_creates_and_opens_draft_without_sending(qtbot, tmp_path) -> None:
    applications, engine, listing_id = _repository(tmp_path)
    try:
        window = MainWindow(
            settings_store=SettingsStore(tmp_path / "settings.json"),
            settings=AppSettings(),
            listing_repository=ListingRepository(engine),
            application_repository=applications,
        )
        qtbot.addWidget(window)
        window.navigation.setCurrentRow(1)
        listing_page = window.pages.currentWidget()
        assert isinstance(listing_page, ListingsPage)
        assert listing_page.on_prepare_application is not None

        listing_page.on_prepare_application(listing_id)

        assert window.navigation.currentRow() == 8
        application_page = window.pages.currentWidget()
        assert isinstance(application_page, ApplicationsPage)
        assert application_page.table.rowCount() == 1
        assert application_page.table.currentRow() == 0
        assert "Solna" in application_page.message.toPlainText()
        saved = applications.list_recent()
        assert len(saved) == 1
        assert saved[0].approved_at is None
    finally:
        engine.dispose()
