"""Create local notifications only when their preference is enabled."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session

from housing_hunter.config.settings import AppSettings
from housing_hunter.database.models import Application, ApplicationStatus, Notification


def record_notification(
    session: Session,
    *,
    preferences: dict[str, bool],
    preference_key: str,
    notification_type: str,
    object_type: str,
    object_id: str,
    dedupe_key: str,
    settings_snapshot: dict[str, Any] | None = None,
) -> bool:
    """Add one enabled notification unless its stable dedupe key already exists."""
    if not preferences.get(preference_key, False):
        return False
    if session.scalar(select(Notification.id).where(Notification.dedupe_key == dedupe_key)):
        return False
    session.add(
        Notification(
            notification_type=notification_type,
            object_type=object_type,
            object_id=object_id,
            dedupe_key=dedupe_key,
            settings_snapshot=settings_snapshot,
        )
    )
    return True


class NotificationService:
    """Evaluate scheduled local reminders without creating an external alert."""

    def __init__(self, engine: Engine) -> None:
        self.engine = engine

    def create_due_application_followups(
        self, settings: AppSettings, *, now: datetime | None = None
    ) -> int:
        """Create one local reminder per submitted application and due date."""
        if not settings.notification_preferences["application_followups"]:
            return 0
        at = now or datetime.now(UTC)
        at = at.replace(tzinfo=UTC) if at.tzinfo is None else at.astimezone(UTC)
        created = 0
        with Session(self.engine) as session, session.begin():
            due = session.scalars(
                select(Application).where(
                    Application.status == ApplicationStatus.SUBMITTED,
                    Application.follow_up_at.is_not(None),
                    Application.follow_up_at <= at,
                )
            ).all()
            for application in due:
                follow_up = application.follow_up_at
                if follow_up is None:
                    continue
                timestamp = (
                    follow_up.replace(tzinfo=UTC)
                    if follow_up.tzinfo is None
                    else follow_up.astimezone(UTC)
                )
                created += record_notification(
                    session,
                    preferences=settings.notification_preferences,
                    preference_key="application_followups",
                    notification_type="application_follow_up",
                    object_type="application",
                    object_id=application.id,
                    dedupe_key=f"application-follow-up:{application.id}:{timestamp.isoformat()}",
                )
        return created
