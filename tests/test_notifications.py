"""Configurable and deduplicated local notification tests."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime, timedelta
from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import select
from sqlalchemy.orm import Session

from housing_hunter.applications.repository import ApplicationRepository
from housing_hunter.config.settings import AppSettings
from housing_hunter.database.engine import create_database_engine
from housing_hunter.database.models import Listing, Notification
from housing_hunter.landlords.repository import LandlordRepository
from housing_hunter.network.repository import NetworkRepository
from housing_hunter.notifications.service import NotificationService


def _database(tmp_path: Path):
    database_path = tmp_path / "notifications.sqlite3"
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database_path.as_posix()}")
    config.attributes["database_path"] = database_path
    config.attributes["backup_dir"] = tmp_path / "backups"
    command.upgrade(config, "head")
    engine = create_database_engine(database_path)
    return engine


def test_notifications_can_be_disabled_per_category(tmp_path) -> None:
    engine = _database(tmp_path)
    preferences = AppSettings().notification_preferences
    preferences["new_landlords"] = False
    preferences["off_market"] = False
    preferences["referrals"] = False
    try:
        LandlordRepository(engine, AppSettings(notification_preferences=preferences)).create(
            name="DEMO landlord"
        )
        network = NetworkRepository(engine, AppSettings(notification_preferences=preferences))
        network.create_opportunity(location="DEMO area")
        network.create_referral()
        with Session(engine) as session:
            assert session.scalars(select(Notification)).all() == []
    finally:
        engine.dispose()


def test_application_followup_notifications_are_due_and_deduplicated(tmp_path) -> None:
    engine = _database(tmp_path)
    try:
        with Session(engine) as session, session.begin():
            listing = Listing(area="Solna")
            session.add(listing)
            session.flush()
            listing_id = listing.id
        repository = ApplicationRepository(engine)
        application_id = repository.create_draft(listing_id)
        message = repository.list_recent()[0].draft_text
        repository.update_draft(application_id, recipient="owner@example.test", message=message)
        repository.approve_exact_content(
            application_id,
            recipient="owner@example.test",
            message=message,
            explicitly_confirmed=True,
        )
        due_date = datetime.now(UTC) - timedelta(days=1)
        assert repository.mark_submitted(
            application_id,
            recipient="owner@example.test",
            message=message,
            follow_up_at=due_date,
        )
        service = NotificationService(engine)
        assert service.create_due_application_followups(AppSettings()) == 1
        assert service.create_due_application_followups(AppSettings()) == 0
        with Session(engine) as session:
            reminders = session.scalars(
                select(Notification).where(
                    Notification.notification_type == "application_follow_up"
                )
            ).all()
            assert len(reminders) == 1
            assert reminders[0].object_id == application_id
            assert session.get(Listing, listing_id) is not None
    finally:
        engine.dispose()


def test_application_followup_notifications_respect_preferences(tmp_path) -> None:
    engine = _database(tmp_path)
    try:
        with Session(engine) as session, session.begin():
            listing = Listing(area="Solna")
            session.add(listing)
            session.flush()
            listing_id = listing.id
        repository = ApplicationRepository(engine)
        application_id = repository.create_draft(listing_id)
        row = repository.list_recent()[0]
        repository.update_draft(
            application_id, recipient="owner@example.test", message=row.draft_text
        )
        repository.approve_exact_content(
            application_id,
            recipient="owner@example.test",
            message=row.draft_text,
            explicitly_confirmed=True,
        )
        repository.mark_submitted(
            application_id,
            recipient="owner@example.test",
            message=row.draft_text,
            follow_up_at=datetime.now(UTC) - timedelta(days=1),
        )
        preferences = AppSettings().notification_preferences
        preferences["application_followups"] = False
        settings = replace(AppSettings(), notification_preferences=preferences)
        assert NotificationService(engine).create_due_application_followups(settings) == 0
        with Session(engine) as session:
            assert session.scalars(select(Notification)).all() == []
    finally:
        engine.dispose()
