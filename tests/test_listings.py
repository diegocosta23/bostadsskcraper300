"""Listing search, table responsiveness, favorites, and export tests."""

from __future__ import annotations

import csv
import time
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from openpyxl import load_workbook
from PySide6.QtCore import Qt, QTimer
from sqlalchemy import select
from sqlalchemy.orm import Session

from housing_hunter.database.engine import create_database_engine
from housing_hunter.database.models import (
    Landlord,
    Listing,
    ListingSource,
    ListingStatus,
    Source,
    SourceAccessMethod,
    SourceStatus,
)
from housing_hunter.listings.export import EXPORT_HEADERS, export_csv, export_excel
from housing_hunter.listings.repository import ListingQuery, ListingRepository
from housing_hunter.listings.table_model import COLUMN_HEADERS, ListingTableModel


def _engine(tmp_path: Path):
    database_path = tmp_path / "listings.sqlite3"
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{database_path.as_posix()}")
    config.attributes["database_path"] = database_path
    config.attributes["backup_dir"] = tmp_path / "backups"
    command.upgrade(config, "head")
    return create_database_engine(database_path)


def _insert_demo_rows(engine, count: int) -> list[str]:
    """Create explicitly labelled performance-only rows in a disposable test DB."""
    ids: list[str] = []
    with Session(engine) as session, session.begin():
        source = Source(
            name="DEMO · test fixture",
            category="DEMO",
            base_url="https://example.invalid/DEMO",
            original_url="https://example.invalid/DEMO",
            access_method=SourceAccessMethod.MANUAL,
            status=SourceStatus.DISABLED,
        )
        landlord = Landlord(name="DEMO · fixture landlord")
        session.add_all((source, landlord))
        session.flush()
        listings = [
            Listing(
                source_id=source.id,
                landlord_id=landlord.id,
                address=f"DEMO · Testgatan {index}",
                area="DEMO · Solna" if index % 2 == 0 else "DEMO · Sundbyberg",
                base_rent_sek=8_000 + (index % 1_000),
                total_cost_sek=8_000 + (index % 1_000),
                total_cost_verified=index % 10 != 0,
                rooms=1 + (index % 4),
                living_area_sqm=25 + float(index % 80),
                contract_type="first_hand",
                publication_date=None,
                queue_requirement="DEMO · Ingen kö" if index % 3 == 0 else "DEMO · Kö krävs",
                status=ListingStatus.ACTIVE if index % 2 == 0 else ListingStatus.UNVERIFIED,
            )
            for index in range(count)
        ]
        session.add_all(listings)
        session.flush()
        ids = [listing.id for listing in listings]
        session.add_all(
            [
                ListingSource(
                    listing_id=listing.id,
                    source_id=source.id,
                    original_url=f"https://example.invalid/DEMO/{index}",
                    normalized_url=f"https://example.invalid/DEMO/{index}",
                    is_primary=True,
                )
                for index, listing in enumerate(listings)
            ]
        )
    return ids


def test_repository_filters_paginates_sorts_and_updates_favorite(tmp_path) -> None:
    engine = _engine(tmp_path)
    try:
        ids = _insert_demo_rows(engine, 31)
        repository = ListingRepository(engine)
        records, count = repository.fetch_page(
            ListingQuery(area="Solna", status="active", page_size=4)
        )
        assert count == 16
        assert len(records) == 4
        assert all(
            record.area == "DEMO · Solna" and record.status == "active" for record in records
        )
        assert records[0].original_url.startswith("https://example.invalid/DEMO/")
        second, _ = repository.fetch_page(ListingQuery(search_text="Testgatan 1", page_size=20))
        assert any("Testgatan 1" in (record.address or "") for record in second)
        cheap, _ = repository.fetch_page(ListingQuery(page_size=10, sort_column=0))
        assert [record.sort_rent_sek for record in cheap] == sorted(
            record.sort_rent_sek for record in cheap
        )
        assert repository.set_favorite(ids[0], True)
        assert repository.fetch_detail(ids[0]).is_favorite  # type: ignore[union-attr]
        assert not repository.set_favorite("not-a-listing", True)
        assert repository.set_status(ids[0], ListingStatus.ARCHIVED)
        assert repository.fetch_detail(ids[0]).status == "archived"  # type: ignore[union-attr]
        with pytest.raises(ValueError, match="status"):
            repository.set_status(ids[0], "invalid")
        verified, verified_count = repository.fetch_page(
            ListingQuery(match_classification="unverified", page_size=50)
        )
        assert verified_count == 31
        assert all(record.match_classification == "unverified" for record in verified)
        with pytest.raises(ValueError, match="classification"):
            repository.fetch_page(ListingQuery(match_classification="unknown"))
    finally:
        engine.dispose()


def test_ten_thousand_demo_rows_sort_under_two_hundred_ms(tmp_path) -> None:
    engine = _engine(tmp_path)
    try:
        _insert_demo_rows(engine, 10_000)
        repository = ListingRepository(engine)
        started = time.perf_counter()
        rows, total = repository.fetch_page(ListingQuery(page_size=200, sort_column=0))
        elapsed_ms = (time.perf_counter() - started) * 1_000
        assert total == 10_000
        assert len(rows) == 200
        assert elapsed_ms < 200, f"10,000 DEMO rows sorted in {elapsed_ms:.1f} ms"
    finally:
        engine.dispose()


def test_async_table_has_fourteen_columns_and_keeps_ui_responsive(qtbot, tmp_path) -> None:
    engine = _engine(tmp_path)
    try:
        _insert_demo_rows(engine, 10_000)
        model = ListingTableModel(ListingRepository(engine))
        heartbeat = QTimer()
        heartbeat.setInterval(5)
        ticks = [0]
        heartbeat.timeout.connect(lambda: ticks.__setitem__(0, ticks[0] + 1))
        heartbeat.start()
        model.reload()
        qtbot.waitUntil(lambda: not model.is_loading, timeout=5_000)
        model.sort(0)
        qtbot.waitUntil(lambda: not model.is_loading, timeout=5_000)
        heartbeat.stop()
        assert model.columnCount() == 14
        assert (
            tuple(model.headerData(i, Qt.Orientation.Horizontal) for i in range(14))
            == COLUMN_HEADERS
        )
        assert ticks[0] > 0
        assert model.total_records == 10_000
    finally:
        engine.dispose()


def test_csv_and_excel_export_all_rows_with_safe_cells_and_links(tmp_path) -> None:
    engine = _engine(tmp_path)
    try:
        ids = _insert_demo_rows(engine, 7)
        with Session(engine) as session, session.begin():
            listing = session.scalar(select(Listing).where(Listing.id == ids[0]))
            assert listing is not None
            listing.address = '=HYPERLINK("https://bad.invalid")'
        repository = ListingRepository(engine)
        query = ListingQuery(area="Solna")
        csv_path = tmp_path / "results.csv"
        xlsx_path = tmp_path / "results.xlsx"
        assert export_csv(repository, query, csv_path) == 4
        with csv_path.open(encoding="utf-8-sig", newline="") as stream:
            rows = list(csv.reader(stream))
        assert tuple(rows[0]) == EXPORT_HEADERS
        assert len(rows) == 5
        assert rows[1][2].startswith("'")

        assert export_excel(repository, query, xlsx_path) == 4
        workbook = load_workbook(xlsx_path, read_only=False)
        sheet = workbook["Annonser"]
        assert tuple(cell.value for cell in sheet[1]) == EXPORT_HEADERS
        assert sheet.max_row == 5
        assert sheet.freeze_panes == "A2"
        assert sheet.auto_filter.ref
        assert sheet[2][2].value.startswith("'")
        assert sheet[2][12].hyperlink.target.startswith("https://example.invalid/DEMO/")
        workbook.close()
    finally:
        engine.dispose()
