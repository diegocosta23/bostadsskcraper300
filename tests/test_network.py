"""Synthetic local tests for the relationship and referral workflows."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from sqlalchemy import select
from sqlalchemy.orm import Session

from housing_hunter.database.engine import create_database_engine
from housing_hunter.database.models import Contact, Referral, ReferralEvent
from housing_hunter.network.repository import NetworkRepository
from housing_hunter.network.templates import landlord_intro, referral_thanks


def _repository(tmp_path: Path) -> tuple[NetworkRepository, object]:
    db = tmp_path / "network.sqlite3"
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{db.as_posix()}")
    config.attributes["database_path"] = db
    config.attributes["backup_dir"] = tmp_path / "backups"
    command.upgrade(config, "head")
    engine = create_database_engine(db)
    return NetworkRepository(engine), engine


def test_contact_opportunity_and_referral_crud_and_privacy_delete(tmp_path) -> None:
    repository, engine = _repository(tmp_path)
    try:
        contact_id = repository.create_contact(
            name="Synthetic contact",
            organization="DEMO company",
            email="business@example.test",
            follow_up_at=datetime.now(UTC) - timedelta(days=1),
            notes="DEMO note",
        )
        assert repository.contacts()[0].business_email == "business@example.test"
        assert len(repository.due_contacts()) == 1
        assert repository.update_contact(contact_id, notes="Updated DEMO note")
        opportunity_id = repository.create_opportunity(
            contact_id=contact_id,
            location="DEMO Solna",
            estimated_rent_sek=10000,
            rooms=2,
            evidence_notes="DEMO user tip",
        )
        assert repository.opportunities()[0].verification_status == "unverified"
        assert repository.update_opportunity(opportunity_id, rooms=3)
        referral_id = repository.create_referral(
            contact_id=contact_id, opportunity_id=opportunity_id
        )
        with pytest.raises(ValueError, match="både annons och off-market"):
            repository.create_referral(
                contact_id=contact_id, listing_id="listing", opportunity_id=opportunity_id
            )
        repository.add_referral_event(referral_id, event_type="called", notes="DEMO follow-up")
        with Session(engine) as session:
            assert session.scalar(
                select(ReferralEvent).where(ReferralEvent.referral_id == referral_id)
            )
        assert repository.delete_contact(contact_id)
        with Session(engine) as session:
            assert session.get(Contact, contact_id) is None
            assert session.get(Referral, referral_id) is None
            assert (
                session.scalar(
                    select(ReferralEvent).where(ReferralEvent.referral_id == referral_id)
                )
                is None
            )
        assert repository.delete_opportunity(opportunity_id)
    finally:
        engine.dispose()


def test_message_templates_are_drafts() -> None:
    intro = landlord_intro(
        name="DEMO", area="Solna", rooms="2", move_in="snart", introduction="Hej"
    )
    thanks = referral_thanks(name="DEMO", context="tipset")
    assert "Vänliga hälsningar" in intro
    assert "skickas" not in intro.lower()
    assert "Tack" in thanks
