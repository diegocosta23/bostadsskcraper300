"""Persist honest scan lifecycle events; unsupported adapters are reported, never faked."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from housing_hunter.config.settings import AppSettings
from housing_hunter.database.models import EventLog, ScanRun, ScanSourceResult
from housing_hunter.notifications.service import NotificationService, record_notification
from housing_hunter.sources.registry import SourceRegistry


class ScanCoordinator:
    """Record scan outcomes while respecting the approved-source registry."""

    def __init__(
        self, engine: Engine, registry: SourceRegistry, settings: AppSettings | None = None
    ) -> None:
        self.engine = engine
        self.registry = registry
        self.settings = settings or AppSettings()
        self.notifications = NotificationService(engine)

    def last_finished_at(self) -> datetime | None:
        with Session(self.engine) as session:
            return session.scalar(
                select(ScanRun.finished_at)
                .where(ScanRun.finished_at.is_not(None))
                .order_by(ScanRun.finished_at.desc())
                .limit(1)
            )

    def run(self, *, trigger: str = "manual") -> str:
        """Run registered adapter hooks or mark each source unavailable honestly."""
        started = datetime.now(UTC)
        run_id = str(uuid4())
        self.notifications.create_due_application_followups(self.settings, now=started)
        sources = self.registry.approved_sources()
        failures = len(sources)  # No source-specific adapters are shipped/configured yet.
        status = "no_sources" if not sources else "completed_with_adapter_gaps"
        with Session(self.engine) as session, session.begin():
            session.add(
                ScanRun(
                    id=run_id,
                    started_at=started,
                    finished_at=datetime.now(UTC),
                    status=status,
                    trigger=trigger,
                    sources_checked=len(sources),
                    failures=failures,
                    duration_ms=int((datetime.now(UTC) - started).total_seconds() * 1000),
                )
            )
            session.flush()
            for source in sources:
                session.add(
                    ScanSourceResult(
                        id=str(uuid4()),
                        scan_run_id=run_id,
                        source_id=source.id,
                        status="adapter_unavailable",
                        started_at=started,
                        finished_at=datetime.now(UTC),
                        items_found=0,
                        items_failed=1,
                        error_code="adapter_unavailable",
                        error_summary=(
                            "Källan är godkänd men saknar installerad källspecifik adapter."
                        ),
                    )
                )
                record_notification(
                    session,
                    preferences=self.settings.notification_preferences,
                    preference_key="failed_scans",
                    notification_type="source_adapter_unavailable",
                    object_type="source",
                    object_id=source.id,
                    dedupe_key=f"adapter-unavailable:{source.id}",
                    settings_snapshot={"source_name": source.name},
                )
            if failures:
                record_notification(
                    session,
                    preferences=self.settings.notification_preferences,
                    preference_key="failed_scans",
                    notification_type="failed_scan",
                    object_type="scan_run",
                    object_id=run_id,
                    dedupe_key=f"failed-scan:{run_id}",
                    settings_snapshot={"sources": len(sources), "failures": failures},
                )
            session.add(
                EventLog(
                    id=str(uuid4()),
                    level="warning" if failures else "info",
                    event_type="scan_finished",
                    scan_run_id=run_id,
                    message=(
                        "Bevakningskörning avslutad utan godkända källor."
                        if not sources
                        else "Bevakningskörning avslutad; godkända källor saknar adapter."
                    ),
                    context={"trigger": trigger, "sources": len(sources), "failures": failures},
                )
            )
        return run_id

    def should_catch_up(self, *, interval_hours: int = 3, now: datetime | None = None) -> bool:
        if interval_hours < 1:
            raise ValueError("interval_hours must be positive")
        latest = self.last_finished_at()
        if latest is None:
            return True
        if latest.tzinfo is None:
            latest = latest.replace(tzinfo=UTC)
        at = now or datetime.now(UTC)
        if at.tzinfo is None:
            at = at.replace(tzinfo=UTC)
        return at - latest >= timedelta(hours=interval_hours)
