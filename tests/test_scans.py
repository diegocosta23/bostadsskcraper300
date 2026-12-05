"""Monitoring lifecycle tests; no live source integrations are used."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path
from threading import Event

from alembic import command
from alembic.config import Config
from sqlalchemy import select
from sqlalchemy.orm import Session

from housing_hunter.database.engine import create_database_engine
from housing_hunter.database.models import (
    EventLog,
    Notification,
    ScanRun,
    ScanSourceResult,
    Source,
    SourceAccessMethod,
    SourceStatus,
)
from housing_hunter.scans.repository import MonitoringRepository
from housing_hunter.scans.scheduler import ScanScheduler
from housing_hunter.scans.service import ScanCoordinator
from housing_hunter.sources.registry import SourceRegistry


def _engine(tmp_path: Path):
    db = tmp_path / "scans.sqlite3"
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.set_main_option("sqlalchemy.url", f"sqlite:///{db.as_posix()}")
    config.attributes["database_path"] = db
    config.attributes["backup_dir"] = tmp_path / "backups"
    command.upgrade(config, "head")
    return create_database_engine(db)


def test_empty_scan_has_real_terminal_status_and_catchup_state(tmp_path) -> None:
    engine = _engine(tmp_path)
    try:
        coordinator = ScanCoordinator(engine, SourceRegistry(engine))
        assert coordinator.should_catch_up()
        run_id = coordinator.run(trigger="startup_catchup")
        assert not coordinator.should_catch_up()
        with Session(engine) as session:
            run = session.get(ScanRun, run_id)
            assert run is not None and run.status == "no_sources"
            event = session.scalar(select(EventLog).where(EventLog.scan_run_id == run_id))
            assert event is not None and event.event_type == "scan_finished"
            assert event.context["sources"] == 0
    finally:
        engine.dispose()


def test_missing_adapter_is_reported_and_notifications_are_deduplicated(tmp_path) -> None:
    engine = _engine(tmp_path)
    try:
        with Session(engine) as session, session.begin():
            session.add(
                Source(
                    name="DEMO approved source",
                    category="feed",
                    base_url="https://source.example.test",
                    original_url="https://source.example.test/feed.xml",
                    access_method=SourceAccessMethod.FEED,
                    status=SourceStatus.APPROVED,
                    terms_checked_at=datetime.now(UTC),
                    terms_summary="DEMO test-only synthetic permission flag",
                    terms_allow_automation=True,
                    robots_checked_at=datetime.now(UTC),
                    robots_result="allowed",
                    reviewer="DEMO test",
                    approved_at=datetime.now(UTC),
                )
            )
        coordinator = ScanCoordinator(engine, SourceRegistry(engine))
        first = coordinator.run()
        second = coordinator.run()
        with Session(engine) as session:
            assert session.get(ScanRun, first).status == "completed_with_adapter_gaps"
            assert (
                session.scalar(
                    select(ScanSourceResult).where(ScanSourceResult.scan_run_id == first)
                ).status
                == "adapter_unavailable"
            )
            notifications = session.scalars(select(Notification)).all()
            assert (
                sum(
                    item.notification_type == "source_adapter_unavailable" for item in notifications
                )
                == 1
            )
            assert sum(item.notification_type == "failed_scan" for item in notifications) == 2
            assert (
                len(
                    session.scalars(
                        select(EventLog).where(EventLog.scan_run_id.in_([first, second]))
                    ).all()
                )
                == 2
            )
        monitoring = MonitoringRepository(engine)
        notification = monitoring.notifications()[0]
        assert monitoring.acknowledge(notification.id)
        assert monitoring.notifications()[0].is_read
    finally:
        engine.dispose()


def test_scheduler_rejects_overlapping_runs() -> None:
    started = Event()
    release = Event()

    class SlowCoordinator:
        def run(self, *, trigger: str) -> str:
            del trigger
            started.set()
            release.wait(timeout=5)
            return "DEMO-run"

        def should_catch_up(self, *, interval_hours: int) -> bool:
            del interval_hours
            return False

    scheduler = ScanScheduler(SlowCoordinator())  # type: ignore[arg-type]
    try:
        assert scheduler.request_scan("manual")
        assert started.wait(timeout=2)
        assert not scheduler.request_scan("manual")
    finally:
        release.set()
        scheduler.stop()
