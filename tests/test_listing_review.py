"""Manual listing review evidence, tri-state classification, score, and UI tests."""

from __future__ import annotations

from datetime import UTC, date, datetime, timedelta
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QDialogButtonBox
from sqlalchemy import select
from sqlalchemy.orm import Session

from housing_hunter.config.settings import AppSettings
from housing_hunter.database.engine import create_database_engine
from housing_hunter.database.models import (
    CriterionEvaluation,
    EventLog,
    Listing,
    ListingSource,
    Notification,
    ScoreExplanation,
    Source,
    SourceAccessMethod,
    SourceStatus,
    VerificationHistory,
)
from housing_hunter.listings.review import (
    REVIEW_CRITERIA,
    CriterionDecision,
    ListingReviewService,
)
from housing_hunter.ui.views.listing_review_dialog import ListingReviewDialog


def _database(tmp_path: Path):
    database_path = tmp_path / "listing-review.sqlite3"
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database_path.as_posix()}")
    config.attributes["database_path"] = database_path
    config.attributes["backup_dir"] = tmp_path / "backups"
    command.upgrade(config, "head")
    engine = create_database_engine(database_path)
    with Session(engine) as session, session.begin():
        source = Source(
            name="DEMO manual listing",
            category="DEMO",
            base_url="https://source.example.test/",
            original_url="https://source.example.test/DEMO/1",
            access_method=SourceAccessMethod.MANUAL,
            status=SourceStatus.DISCOVERED,
        )
        session.add(source)
        session.flush()
        listing = Listing(
            source_id=source.id,
            area="Solna",
            base_rent_sek=9_000,
            mandatory_charges_sek=500,
            total_cost_sek=9_500,
            total_cost_verified=True,
            rooms=2,
            living_area_sqm=54.5,
            contract_type="first_hand",
            duration_type="indefinite",
            allocation_method="direct_application",
            availability_date=date.today(),
            publication_date=date.today(),
            phone="08-123456",
            organizational_email="rent@example.test",
            queue_requirement="not_required",
            application_procedure="Contact the owner by email.",
        )
        session.add(listing)
        session.flush()
        session.add(
            ListingSource(
                listing_id=listing.id,
                source_id=source.id,
                original_url=source.original_url,
                normalized_url=source.original_url,
                is_primary=True,
            )
        )
        listing_id = listing.id
    return engine, listing_id


def _decisions(result: str = "pass") -> dict[str, CriterionDecision]:
    return {
        key: CriterionDecision(result=result, evidence="DEMO source states this fact")
        for key in REVIEW_CRITERIA
    }


def test_review_persists_manual_evidence_classification_and_score(tmp_path) -> None:
    engine, listing_id = _database(tmp_path)
    service = ListingReviewService(engine)
    try:
        record = service.get(listing_id)
        assert record is not None
        assert record.original_url == "https://source.example.test/DEMO/1"
        facts = {
            "area": record.area,
            "base_rent_sek": record.base_rent_sek,
            "mandatory_charges_sek": record.mandatory_charges_sek,
            "total_cost_sek": record.total_cost_sek,
            "total_cost_verified": record.total_cost_verified,
            "rooms": record.rooms,
            "living_area_sqm": record.living_area_sqm,
            "contract_type": record.contract_type,
            "duration_type": record.duration_type,
            "allocation_method": record.allocation_method,
            "availability_date": record.availability_date,
            "publication_date": record.publication_date,
            "phone": record.phone,
            "organizational_email": record.organizational_email,
            "queue_requirement": record.queue_requirement,
            "application_procedure": record.application_procedure,
            "employment_requirement": record.employment_requirement,
            "income_requirement": record.income_requirement,
            "credit_requirement": record.credit_requirement,
        }
        facts["availability_date"] = date.today() + timedelta(days=1)
        classification, score = service.save(
            listing_id,
            facts=facts,
            decisions=_decisions(),
            settings=AppSettings(),
            now=datetime.now(UTC),
        )
        assert classification == "verified"
        assert score > 0
        saved = service.get(listing_id)
        assert saved is not None
        assert saved.match_classification == "verified"
        assert saved.match_score == score
        assert all(saved.criteria[key].result == "pass" for key in REVIEW_CRITERIA)
        with Session(engine) as session:
            assert session.scalar(
                select(VerificationHistory).where(
                    VerificationHistory.listing_id == listing_id,
                    VerificationHistory.verified_by == "user_review",
                )
            )
            explanation = session.scalar(
                select(ScoreExplanation).where(ScoreExplanation.listing_id == listing_id)
            )
            assert explanation is not None
            assert explanation.factor_points["queue_free"] == 25
            assert (
                session.scalar(
                    select(Notification).where(
                        Notification.object_id == listing_id,
                        Notification.notification_type == "new_apartment",
                    )
                ).notification_type
                == "new_apartment"
            )
            assert session.scalar(
                select(Notification).where(
                    Notification.object_id == listing_id,
                    Notification.notification_type == "availability_changed",
                )
            )
            assert session.scalar(select(EventLog).where(EventLog.event_type == "listing_reviewed"))
            assert session.scalar(
                select(CriterionEvaluation).where(
                    CriterionEvaluation.listing_id == listing_id,
                    CriterionEvaluation.criterion_key == "budget",
                )
            )
    finally:
        engine.dispose()


def test_any_failed_hard_filter_excludes_and_unknown_never_passes(tmp_path) -> None:
    engine, listing_id = _database(tmp_path)
    service = ListingReviewService(engine)
    try:
        record = service.get(listing_id)
        assert record is not None
        facts = {
            field: getattr(record, field)
            for field in (
                "area",
                "base_rent_sek",
                "mandatory_charges_sek",
                "total_cost_sek",
                "total_cost_verified",
                "rooms",
                "living_area_sqm",
                "contract_type",
                "duration_type",
                "allocation_method",
                "availability_date",
                "publication_date",
                "phone",
                "organizational_email",
                "queue_requirement",
                "application_procedure",
                "employment_requirement",
                "income_requirement",
                "credit_requirement",
            )
        }
        decisions = _decisions()
        decisions["rooms"] = CriterionDecision("fail", "DEMO listing requires 3 rooms")
        assert (
            service.save(listing_id, facts=facts, decisions=decisions, settings=AppSettings())[0]
            == "excluded"
        )
        decisions["rooms"] = CriterionDecision("unknown")
        decisions["budget"] = CriterionDecision("unknown")
        assert (
            service.save(listing_id, facts=facts, decisions=decisions, settings=AppSettings())[0]
            == "unverified"
        )
        with Session(engine) as session:
            assert (
                session.scalar(select(Notification).where(Notification.object_id == listing_id))
                is None
            )
    finally:
        engine.dispose()


def test_review_requires_evidence_for_pass_and_verified_total_cost(tmp_path) -> None:
    engine, listing_id = _database(tmp_path)
    service = ListingReviewService(engine)
    try:
        record = service.get(listing_id)
        assert record is not None
        facts = {
            field: getattr(record, field)
            for field in (
                "area",
                "base_rent_sek",
                "mandatory_charges_sek",
                "total_cost_sek",
                "total_cost_verified",
                "rooms",
                "living_area_sqm",
                "contract_type",
                "duration_type",
                "allocation_method",
                "availability_date",
                "publication_date",
                "phone",
                "organizational_email",
                "queue_requirement",
                "application_procedure",
                "employment_requirement",
                "income_requirement",
                "credit_requirement",
            )
        }
        decisions = _decisions()
        decisions["location"] = CriterionDecision("pass", "  ")
        with pytest.raises(ValueError, match="Evidence is required"):
            service.save(listing_id, facts=facts, decisions=decisions, settings=AppSettings())
        decisions = _decisions()
        facts["allocation_method"] = "queue_points"
        with pytest.raises(ValueError, match="tillåten metod utan köpoäng"):
            service.save(listing_id, facts=facts, decisions=decisions, settings=AppSettings())
        facts["allocation_method"] = "direct_application"
        facts["total_cost_verified"] = False
        facts["total_cost_sek"] = None
        with pytest.raises(ValueError, match="Budget kan bara godkännas"):
            service.save(listing_id, facts=facts, decisions=_decisions(), settings=AppSettings())
    finally:
        engine.dispose()


def test_review_dialog_saves_explicit_user_decisions(qtbot, tmp_path) -> None:
    engine, listing_id = _database(tmp_path)
    service = ListingReviewService(engine)
    try:
        record = service.get(listing_id)
        assert record is not None
        dialog = ListingReviewDialog(service, record, AppSettings())
        qtbot.addWidget(dialog)
        for key in REVIEW_CRITERIA:
            dialog.decision_controls[key].setCurrentIndex(
                dialog.decision_controls[key].findData("pass")
            )
            dialog.evidence_controls[key].setText("DEMO manually checked source")
        save = dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Save)
        qtbot.mouseClick(save, Qt.MouseButton.LeftButton)
        assert dialog.result() == QDialog.DialogCode.Accepted
        assert service.get(listing_id).match_classification == "verified"  # type: ignore[union-attr]
    finally:
        engine.dispose()
