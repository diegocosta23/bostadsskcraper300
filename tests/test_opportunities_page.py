"""Classification buckets and isolated off-market opportunity UI tests."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy.orm import Session

from housing_hunter.database.engine import create_database_engine
from housing_hunter.database.models import Listing
from housing_hunter.listings.repository import ListingRepository
from housing_hunter.network.repository import NetworkRepository
from housing_hunter.ui.views.opportunities_page import OpportunitiesPage


def _engine(tmp_path: Path):
    database_path = tmp_path / "opportunities.sqlite3"
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database_path.as_posix()}")
    config.attributes["database_path"] = database_path
    config.attributes["backup_dir"] = tmp_path / "backups"
    command.upgrade(config, "head")
    return create_database_engine(database_path)


def test_opportunity_tabs_filter_classification_and_separate_off_market(qtbot, tmp_path) -> None:
    engine = _engine(tmp_path)
    try:
        with Session(engine) as session, session.begin():
            session.add_all(
                [
                    Listing(
                        area="DEMO Solna",
                        match_classification="verified",
                        address="DEMO verified",
                    ),
                    Listing(
                        area="DEMO Solna",
                        match_classification="unverified",
                        address="DEMO unknown evidence",
                    ),
                    Listing(
                        area="DEMO Solna",
                        match_classification="excluded",
                        address="DEMO failed requirement",
                    ),
                ]
            )
        network = NetworkRepository(engine)
        network.create_opportunity(
            location="DEMO Sundbyberg",
            estimated_rent_sek=10_000,
            evidence_notes="DEMO user tip",
        )
        page = OpportunitiesPage(ListingRepository(engine), network)
        qtbot.addWidget(page)
        qtbot.waitUntil(lambda: all(not model.is_loading for model in page.models.values()))

        assert page.tabs.count() == 4
        assert page.tabs.tabText(0) == "Verifierade"
        assert page.models["verified"].total_records == 1
        assert page.models["unverified"].total_records == 1
        assert page.models["excluded"].total_records == 1
        assert page.off_market_table.rowCount() == 1
        assert "off-market-tips" in page.off_market_count.text()
    finally:
        engine.dispose()
