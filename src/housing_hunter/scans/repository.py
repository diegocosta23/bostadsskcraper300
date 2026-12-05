"""Read-only monitoring queries and notification acknowledgement."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from housing_hunter.database.models import EventLog, Notification, ScanRun


@dataclass(frozen=True, slots=True)
class EventRow:
    id: str
    occurred_at: datetime
    level: str
    event_type: str
    message: str
    run_id: str | None


@dataclass(frozen=True, slots=True)
class NotificationRow:
    id: str
    created_at: datetime
    notification_type: str
    object_type: str
    object_id: str
    is_read: bool


@dataclass(frozen=True, slots=True)
class ScanRow:
    id: str
    started_at: datetime
    finished_at: datetime | None
    status: str
    trigger: str
    sources_checked: int
    failures: int


class MonitoringRepository:
    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def events(self, *, limit: int = 500) -> list[EventRow]:
        with Session(self.engine) as session:
            rows = session.scalars(
                select(EventLog).order_by(EventLog.occurred_at.desc()).limit(limit)
            ).all()
            return [
                EventRow(
                    row.id, row.occurred_at, row.level, row.event_type, row.message, row.scan_run_id
                )
                for row in rows
            ]

    def notifications(
        self, *, unread_only: bool = False, limit: int = 500
    ) -> list[NotificationRow]:
        query = select(Notification).order_by(Notification.created_at.desc()).limit(limit)
        if unread_only:
            query = query.where(Notification.read_at.is_(None))
        with Session(self.engine) as session:
            rows = session.scalars(query).all()
            return [
                NotificationRow(
                    row.id,
                    row.created_at,
                    row.notification_type,
                    row.object_type,
                    row.object_id,
                    row.read_at is not None,
                )
                for row in rows
            ]

    def acknowledge(self, notification_id: str) -> bool:
        with Session(self.engine) as session, session.begin():
            row = session.get(Notification, notification_id)
            if row is None or row.read_at is not None:
                return False
            row.read_at = datetime.now(UTC)
            return True

    def scans(self, *, limit: int = 100) -> list[ScanRow]:
        with Session(self.engine) as session:
            rows = session.scalars(
                select(ScanRun).order_by(ScanRun.started_at.desc()).limit(limit)
            ).all()
            return [
                ScanRow(
                    row.id,
                    row.started_at,
                    row.finished_at,
                    row.status,
                    row.trigger,
                    row.sources_checked,
                    row.failures,
                )
                for row in rows
            ]
